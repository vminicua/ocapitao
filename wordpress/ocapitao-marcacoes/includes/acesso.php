<?php
defined( 'ABSPATH' ) || exit;

const OCAPITAO_COOKIE = '__Host-ocapitao';
// [ sem atividade, total ] em segundos.
const OCAPITAO_SESSAO = array(
	'barbeiro' => array( 1800, 28800 ),
	'admin'    => array( 900, 7200 ),
);
const OCAPITAO_FALHAS_POR_ORIGEM = 30;

function ocapitao_local(): bool {
	return in_array( wp_parse_url( home_url(), PHP_URL_HOST ), array( 'localhost', '127.0.0.1' ), true );
}

function ocapitao_ligacao_segura(): bool {
	return is_ssl() || ocapitao_local();
}

function ocapitao_erro( string $texto, int $estado ): WP_Error {
	return new WP_Error( 'ocapitao', $texto, array( 'status' => $estado ) );
}

/** Minutos que faltam para poder tentar outra vez, ou 0. */
function ocapitao_espera( string $chave ): int {
	global $wpdb;
	$ate = (int) $wpdb->get_var( $wpdb->prepare( 'SELECT ate FROM ' . ocapitao_tabela( 'tentativas' ) . ' WHERE chave = %s', $chave ) );
	return $ate > time() ? (int) ceil( ( $ate - time() ) / 60 ) : 0;
}

/** As falhas esquecem-se ao fim de $memoria segundos sem novas tentativas. */
function ocapitao_registar_falha( string $chave, int $memoria, callable $bloqueio ): void {
	global $wpdb;
	$tabela = ocapitao_tabela( 'tentativas' );
	$wpdb->query( $wpdb->prepare(
		"INSERT INTO $tabela (chave, falhas, ate, ultima) VALUES (%s, 1, 0, %d) ON DUPLICATE KEY UPDATE falhas = IF(ultima < %d, 1, falhas + 1), ultima = VALUES(ultima)",
		$chave, time(), time() - $memoria
	) );
	$falhas = (int) $wpdb->get_var( $wpdb->prepare( "SELECT falhas FROM $tabela WHERE chave = %s", $chave ) );
	$tempo  = $bloqueio( $falhas );
	if ( $tempo ) {
		$wpdb->update( $tabela, array( 'ate' => time() + $tempo ), array( 'chave' => $chave ) );
	}
}

function ocapitao_procurar_conta( string $entrada ): ?object {
	global $wpdb;
	$iguais = array_filter(
		$wpdb->get_results( 'SELECT * FROM ' . ocapitao_tabela( 'contas' ) ),
		fn( $conta ) => in_array( $entrada, (array) json_decode( $conta->entradas, true ), true )
	);
	// Dois "Ana": nenhum entra pelo nome próprio, só pelo email ou utilizador.
	return 1 === count( $iguais ) ? reset( $iguais ) : null;
}

function ocapitao_entrar( string $entrada, string $segredo ) {
	global $wpdb;
	$entrada = mb_strtolower( trim( $entrada ) );
	if ( '' === $entrada || '' === $segredo || strlen( $entrada ) > 200 || strlen( $segredo ) > 200 ) {
		return ocapitao_erro( 'Escreva o utilizador e o PIN.', 400 );
	}
	$conta  = ocapitao_procurar_conta( $entrada );
	$chave  = $conta ? "conta:{$conta->id}" : 'nome:' . ocapitao_marca( $entrada );
	$origem = 'ip:' . ocapitao_origem();

	return ocapitao_com_cadeado( "entrar-$chave", function () use ( $wpdb, $conta, $segredo, $chave, $origem ) {
		$espera = max( ocapitao_espera( $chave ), ocapitao_espera( $origem ) );
		if ( $espera ) {
			return ocapitao_erro( "Demasiadas tentativas. Tente daqui a $espera min.", 429 );
		}
		// Sem conta faz-se a mesma conta, para o tempo de resposta não revelar quem existe.
		$certo = ocapitao_confere( $segredo, $conta->sal ?? 'nada', (int) ( $conta->voltas ?? 1200000 ), $conta->prova ?? str_repeat( '0', 64 ), wp_salt( 'auth' ) );
		if ( ! $conta || ! $certo ) {
			ocapitao_registar_falha( $chave, DAY_IN_SECONDS, 'ocapitao_bloqueio' );
			ocapitao_registar_falha( $origem, HOUR_IN_SECONDS, fn( $falhas ) => $falhas >= OCAPITAO_FALHAS_POR_ORIGEM ? HOUR_IN_SECONDS : 0 );
			return ocapitao_erro( 'Utilizador ou PIN errado.', 401 );
		}
		$wpdb->delete( ocapitao_tabela( 'tentativas' ), array( 'chave' => $chave ) );
		$ficha = bin2hex( random_bytes( 32 ) );
		$wpdb->insert( ocapitao_tabela( 'sessoes' ), array( 'marca' => hash( 'sha256', $ficha ), 'conta' => $conta->id, 'criada' => time(), 'vista' => time() ) );
		ocapitao_cookie( $ficha );
		return $conta;
	} );
}

function ocapitao_cookie( string $valor ): void {
	setcookie( OCAPITAO_COOKIE, $valor, array(
		'expires' => '' === $valor ? 1 : 0, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Strict',
	) );
}

/** Conta da sessão atual. Papel e permissões são lidos da base em cada pedido. */
function ocapitao_conta_atual(): ?object {
	global $wpdb;
	$ficha = (string) ( $_COOKIE[ OCAPITAO_COOKIE ] ?? '' );
	if ( ! preg_match( '/^[0-9a-f]{64}$/', $ficha ) ) {
		return null;
	}
	$marca = hash( 'sha256', $ficha );
	$conta = $wpdb->get_row( $wpdb->prepare(
		'SELECT c.*, s.criada, s.vista FROM ' . ocapitao_tabela( 'sessoes' ) . ' s JOIN ' . ocapitao_tabela( 'contas' ) . ' c ON c.id = s.conta WHERE s.marca = %s',
		$marca
	) );
	if ( ! $conta || ! isset( OCAPITAO_SESSAO[ $conta->papel ] ) ) {
		return null;
	}
	[ $parada, $total ] = OCAPITAO_SESSAO[ $conta->papel ];
	if ( $conta->vista < time() - $parada || $conta->criada < time() - $total ) {
		$wpdb->delete( ocapitao_tabela( 'sessoes' ), array( 'marca' => $marca ) );
		return null;
	}
	$wpdb->update( ocapitao_tabela( 'sessoes' ), array( 'vista' => time() ), array( 'marca' => $marca ) );
	return $conta;
}

function ocapitao_sair(): void {
	global $wpdb;
	$wpdb->delete( ocapitao_tabela( 'sessoes' ), array( 'marca' => hash( 'sha256', (string) ( $_COOKIE[ OCAPITAO_COOKIE ] ?? '' ) ) ) );
	ocapitao_cookie( '' );
}

/** Recebe as contas da loja. Quem mudou de PIN ou perdeu o acesso fica logo sem sessão. */
function ocapitao_guardar_contas( array $contas ): void {
	global $wpdb;
	$tabela  = ocapitao_tabela( 'contas' );
	$antigas = $wpdb->get_results( "SELECT id, prova, papel FROM $tabela", OBJECT_K );
	$ficam   = array();
	foreach ( $contas as $conta ) {
		$segredo = ocapitao_ler_segredo( (string) ( $conta['segredo'] ?? '' ) );
		$papel   = (string) ( $conta['papel'] ?? '' );
		$id      = (int) ( $conta['id'] ?? 0 );
		if ( ! $segredo || ! $id || ! isset( OCAPITAO_SESSAO[ $papel ] ) ) {
			continue;
		}
		$prova = ocapitao_prova( $segredo['resumo'], wp_salt( 'auth' ) );
		$wpdb->replace( $tabela, array(
			'id' => $id, 'nome' => ocapitao_texto( $conta['nome'] ?? '', 200 ), 'papel' => $papel,
			'entradas' => wp_json_encode( array_map( fn( $e ) => mb_strtolower( (string) $e ), (array) ( $conta['entradas'] ?? array() ) ) ),
			'colaborador' => ocapitao_texto( $conta['colaborador'] ?? '', 36 ),
			'sal' => $segredo['sal'], 'voltas' => $segredo['voltas'], 'prova' => $prova,
		) );
		$ficam[] = $id;
		if ( isset( $antigas[ $id ] ) && ( $antigas[ $id ]->prova !== $prova || $antigas[ $id ]->papel !== $papel ) ) {
			$wpdb->delete( ocapitao_tabela( 'sessoes' ), array( 'conta' => $id ) );
			$wpdb->delete( ocapitao_tabela( 'tentativas' ), array( 'chave' => "conta:$id" ) );
		}
	}
	foreach ( array_diff( array_keys( $antigas ), $ficam ) as $id ) {
		$wpdb->delete( $tabela, array( 'id' => $id ) );
		$wpdb->delete( ocapitao_tabela( 'sessoes' ), array( 'conta' => $id ) );
	}
}
