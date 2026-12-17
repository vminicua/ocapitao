<?php
defined( 'ABSPATH' ) || exit;

function ocapitao_tabela( string $nome ): string {
	global $wpdb;
	return $wpdb->prefix . 'ocapitao_' . $nome;
}

function ocapitao_instalar(): void {
	global $wpdb;
	require_once ABSPATH . 'wp-admin/includes/upgrade.php';
	$c = 'ENGINE=InnoDB ' . $wpdb->get_charset_collate();
	$t = 'ocapitao_tabela';
	dbDelta( "CREATE TABLE {$t('marcacoes')} (
		id char(36) NOT NULL,
		criada int unsigned NOT NULL,
		servico char(36) NOT NULL,
		servico_nome varchar(150) NOT NULL,
		barbeiro char(36) NOT NULL,
		qualquer tinyint(1) NOT NULL DEFAULT 0,
		inicio int unsigned NOT NULL,
		fim int unsigned NOT NULL,
		nome varchar(150) NOT NULL DEFAULT '',
		telefone varchar(25) NOT NULL DEFAULT '',
		telefone_marca char(64) NOT NULL,
		origem char(64) NOT NULL,
		estado varchar(12) NOT NULL DEFAULT 'pendente',
		motivo varchar(200) NOT NULL DEFAULT '',
		PRIMARY KEY  (id),
		KEY estado (estado,inicio),
		KEY telefone_marca (telefone_marca),
		KEY origem (origem,criada)
	) $c;" );
	dbDelta( "CREATE TABLE {$t('contas')} (
		id bigint unsigned NOT NULL,
		nome varchar(200) NOT NULL,
		entradas text NOT NULL,
		papel varchar(12) NOT NULL,
		colaborador varchar(36) NOT NULL DEFAULT '',
		sal varchar(128) NOT NULL,
		voltas int unsigned NOT NULL,
		prova char(64) NOT NULL,
		PRIMARY KEY  (id)
	) $c;" );
	dbDelta( "CREATE TABLE {$t('sessoes')} (
		marca char(64) NOT NULL,
		conta bigint unsigned NOT NULL,
		criada int unsigned NOT NULL,
		vista int unsigned NOT NULL,
		PRIMARY KEY  (marca),
		KEY conta (conta)
	) $c;" );
	dbDelta( "CREATE TABLE {$t('tentativas')} (
		chave varchar(80) NOT NULL,
		falhas int unsigned NOT NULL DEFAULT 0,
		ate int unsigned NOT NULL DEFAULT 0,
		ultima int unsigned NOT NULL DEFAULT 0,
		PRIMARY KEY  (chave)
	) $c;" );
	dbDelta( "CREATE TABLE {$t('agenda')} (
		id char(36) NOT NULL,
		barbeiro char(36) NOT NULL,
		inicio int unsigned NOT NULL,
		fim int unsigned NOT NULL,
		cliente varchar(150) NOT NULL,
		servico varchar(500) NOT NULL,
		estado varchar(20) NOT NULL,
		PRIMARY KEY  (id),
		KEY barbeiro (barbeiro,inicio)
	) $c;" );
	dbDelta( "CREATE TABLE {$t('vendas')} (
		id char(36) NOT NULL,
		em int unsigned NOT NULL,
		area varchar(20) NOT NULL,
		estado varchar(20) NOT NULL,
		descricao varchar(255) NOT NULL DEFAULT '',
		vendedor varchar(200) NOT NULL DEFAULT '',
		recibo varchar(40) NOT NULL DEFAULT '',
		total decimal(12,2) NOT NULL DEFAULT 0,
		desconto decimal(12,2) NOT NULL DEFAULT 0,
		divida decimal(12,2) NOT NULL DEFAULT 0,
		pagamentos text NOT NULL,
		PRIMARY KEY  (id),
		KEY em (em)
	) $c;" );
	update_option( 'ocapitao_versao', OCAPITAO_VERSAO );
}

/** O que a loja enviou: negocio, servicos, barbeiros, ocupado e recebido_em. */
function ocapitao_loja(): array {
	$loja = get_option( 'ocapitao_loja' );
	return is_array( $loja ) ? $loja : array();
}

/** Ligações escolhidas no menu O Capitão do WordPress. Um campo vazio não aparece no site. */
function ocapitao_ligacoes(): array {
	$guardadas = get_option( 'ocapitao_ligacoes' );
	return ( is_array( $guardadas ) ? $guardadas : array() ) + array(
		'instagram' => '', 'facebook' => '', 'tiktok' => '', 'revista' => '', 'revista_capa' => '',
		'mapa_texto' => '6HGR+8GQ Chinguize', 'mapa_ponto' => '-25.774162,32.591359',
	);
}

/** O primeiro dia com horas livres com qualquer barbeiro, e essas horas. */
function ocapitao_proximas_horas( int $quantas ): array {
	if ( ! ocapitao_aberto_a_marcacoes() ) {
		return array();
	}
	for ( $i = 0; $i <= 7; $i++ ) {
		$dia    = ( new DateTimeImmutable( 'today', ocapitao_fuso() ) )->modify( "+$i day" )->format( 'Y-m-d' );
		$contas = ocapitao_horas_do_pedido( '', '', $dia );
		if ( ! is_wp_error( $contas ) && $contas['livres'] ) {
			return array( 'dia' => $dia, 'daqui_a' => $i, 'horas' => array_slice( array_keys( $contas['livres'] ), 0, $quantas ) );
		}
	}
	return array();
}

/** Esquece a loja: chave, agenda, vendas, contas, sessões e marcações. */
function ocapitao_apagar_dados(): void {
	global $wpdb;
	delete_option( 'ocapitao_chave' );
	delete_option( 'ocapitao_loja' );
	foreach ( array( 'marcacoes', 'contas', 'sessoes', 'tentativas', 'agenda', 'vendas' ) as $nome ) {
		$wpdb->query( 'DELETE FROM ' . ocapitao_tabela( $nome ) );
	}
}

/** Serviços da loja, ou o menu oficial enquanto a loja não estiver ligada. */
function ocapitao_servicos(): array {
	$loja = ocapitao_loja();
	if ( ! empty( $loja['servicos'] ) ) {
		return $loja['servicos'];
	}
	return json_decode( (string) file_get_contents( OCAPITAO_PASTA . 'dados/menu.json' ), true ) ?: array();
}

/** Só se aceitam marcações se a loja deu sinal nos últimos três dias. */
function ocapitao_aberto_a_marcacoes(): bool {
	$loja = ocapitao_loja();
	return ! empty( $loja['barbeiros'] ) && ! empty( $loja['servicos'] ) && ( $loja['recebido_em'] ?? 0 ) > time() - 3 * DAY_IN_SECONDS;
}

/** Períodos ocupados: os da loja mais as marcações do site que ela ainda não recebeu. */
function ocapitao_ocupado(): array {
	global $wpdb;
	$ocupado   = array_map( fn( $item ) => array( $item['barbeiro'], $item['inicio'], $item['fim'] ), ocapitao_loja()['ocupado'] ?? array() );
	$pendentes = $wpdb->get_results( 'SELECT barbeiro, inicio, fim FROM ' . ocapitao_tabela( 'marcacoes' ) . " WHERE estado = 'pendente'" );
	foreach ( $pendentes as $item ) {
		$ocupado[] = array( $item->barbeiro, (int) $item->inicio, (int) $item->fim );
	}
	return $ocupado;
}

/** Corre a função com um cadeado na base de dados: só um pedido de cada vez. */
function ocapitao_com_cadeado( string $nome, callable $funcao ) {
	global $wpdb;
	$nome = substr( 'ocap_' . md5( DB_NAME . $wpdb->prefix . $nome ), 0, 60 );
	if ( '1' !== (string) $wpdb->get_var( $wpdb->prepare( 'SELECT GET_LOCK(%s, 10)', $nome ) ) ) {
		return new WP_Error( 'ocupado', 'O site está com muito movimento. Tente outra vez.', array( 'status' => 503 ) );
	}
	try {
		return $funcao();
	} finally {
		$wpdb->query( $wpdb->prepare( 'SELECT RELEASE_LOCK(%s)', $nome ) );
	}
}

/** Guarda só uma marca irreversível de um IP ou telefone. */
function ocapitao_marca( string $valor ): string {
	return hash_hmac( 'sha256', $valor, wp_salt( 'nonce' ) );
}

function ocapitao_origem(): string {
	return ocapitao_marca( (string) ( $_SERVER['REMOTE_ADDR'] ?? '' ) );
}
