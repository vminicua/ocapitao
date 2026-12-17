<?php
defined( 'ABSPATH' ) || exit;

const OCAPITAO_API = 'ocapitao/v1';
const OCAPITAO_DIAS_A_FRENTE = 30;
const OCAPITAO_ANTECEDENCIA = 3600;
const OCAPITAO_MINUTOS_SEM_SERVICO = 30;
const OCAPITAO_MARCACOES_POR_HORA = 10;
const OCAPITAO_MARCACOES_POR_TELEFONE = 3;

add_action( 'rest_api_init', function () {
	$rotas = array(
		array( 'catalogo', 'GET', 'ocapitao_api_catalogo', '__return_true' ),
		array( 'horas', 'GET', 'ocapitao_api_horas', '__return_true' ),
		array( 'marcacoes', 'POST', 'ocapitao_api_marcar', 'ocapitao_mesma_casa' ),
		array( 'area/entrar', 'POST', 'ocapitao_api_entrar', 'ocapitao_mesma_casa' ),
		array( 'area/sair', 'POST', 'ocapitao_api_sair', 'ocapitao_mesma_casa' ),
		array( 'area/eu', 'GET', 'ocapitao_api_eu', 'ocapitao_mesma_casa' ),
		array( 'area/agenda', 'GET', 'ocapitao_api_agenda', 'ocapitao_mesma_casa' ),
		array( 'area/contas', 'GET', 'ocapitao_api_contas', 'ocapitao_mesma_casa' ),
		array( 'loja/pendentes', 'GET', 'ocapitao_api_pendentes', 'ocapitao_e_a_loja' ),
		array( 'loja/agenda', 'POST', 'ocapitao_api_receber_agenda', 'ocapitao_e_a_loja' ),
		array( 'loja/vendas', 'POST', 'ocapitao_api_receber_vendas', 'ocapitao_e_a_loja' ),
	);
	foreach ( $rotas as [ $caminho, $metodo, $funcao, $permissao ] ) {
		register_rest_route( OCAPITAO_API, '/' . $caminho, array(
			'methods' => $metodo, 'callback' => $funcao, 'permission_callback' => $permissao,
		) );
	}
} );

// Nada disto pode ficar guardado em cache nem ser lido por outros sites.
add_filter( 'rest_post_dispatch', function ( $resposta, $servidor, $pedido ) {
	if ( str_starts_with( $pedido->get_route(), '/' . OCAPITAO_API ) ) {
		$resposta->header( 'Cache-Control', 'no-store, private' );
		$resposta->header( 'X-LiteSpeed-Cache-Control', 'no-cache' );
	}
	return $resposta;
}, 10, 3 );
add_filter( 'rest_pre_serve_request', function ( $servido, $resultado, $pedido ) {
	if ( str_starts_with( $pedido->get_route(), '/' . OCAPITAO_API ) ) {
		header_remove( 'Access-Control-Allow-Origin' );
		header_remove( 'Access-Control-Allow-Credentials' );
	}
	return $servido;
}, 20, 3 );

/* ---------------------------------------------------------------- permissões */

/** Pedidos só das nossas páginas: cabeçalho próprio e a mesma origem. */
function ocapitao_mesma_casa( WP_REST_Request $pedido ) {
	$origem = $pedido->get_header( 'origin' );
	$casa   = wp_parse_url( home_url() );
	$nossa  = $casa['scheme'] . '://' . $casa['host'] . ( isset( $casa['port'] ) ? ':' . $casa['port'] : '' );
	if ( ! ocapitao_ligacao_segura() || '1' !== $pedido->get_header( 'x-capitao' ) || ( $origem && $origem !== $nossa ) ) {
		return ocapitao_erro( 'Pedido recusado.', 403 );
	}
	return true;
}

function ocapitao_e_a_loja( WP_REST_Request $pedido ) {
	$marca = (string) get_option( 'ocapitao_chave', '' );
	$chave = (string) $pedido->get_header( 'x-capitao-chave' );
	if ( ! ocapitao_ligacao_segura() || 64 !== strlen( $marca ) || strlen( $chave ) < 40 || ! hash_equals( $marca, hash( 'sha256', $chave ) ) ) {
		return ocapitao_erro( 'Chave errada.', 401 );
	}
	return true;
}

/* ---------------------------------------------------------------- marcações */

function ocapitao_fuso(): DateTimeZone {
	return new DateTimeZone( ocapitao_loja()['negocio']['fuso'] ?? 'Africa/Maputo' );
}

function ocapitao_hora( int $momento ): string {
	return ( new DateTimeImmutable( "@$momento" ) )->setTimezone( ocapitao_fuso() )->format( 'H:i' );
}

function ocapitao_dia( int $momento ): string {
	return ( new DateTimeImmutable( "@$momento" ) )->setTimezone( ocapitao_fuso() )->format( 'Y-m-d' );
}

/** Bilhete assinado: prova que o formulário foi aberto por uma pessoa há uns segundos. */
function ocapitao_bilhete( ?int $hora = null ): string {
	$hora ??= time();
	return $hora . '.' . hash_hmac( 'sha256', "bilhete-$hora", wp_salt( 'nonce' ) );
}

function ocapitao_bilhete_valido( string $bilhete ): bool {
	$hora = (int) strtok( $bilhete, '.' );
	return hash_equals( ocapitao_bilhete( $hora ), $bilhete ) && $hora <= time() - 3 && $hora > time() - 3 * HOUR_IN_SECONDS;
}

function ocapitao_api_catalogo() {
	$loja = ocapitao_loja();
	if ( ! ocapitao_aberto_a_marcacoes() ) {
		return array( 'aberto' => false, 'telefone' => $loja['negocio']['telefone'] ?? '' );
	}
	$dias = array();
	$hoje = new DateTimeImmutable( 'today', ocapitao_fuso() );
	for ( $i = 0; $i <= OCAPITAO_DIAS_A_FRENTE; $i++ ) {
		$dia    = $hoje->modify( "+$i day" )->format( 'Y-m-d' );
		$dias[] = array( 'dia' => $dia, 'aberto' => null !== ocapitao_janela( $loja['negocio'], $dia ) );
	}
	return array(
		'aberto' => true, 'servicos' => $loja['servicos'], 'barbeiros' => $loja['barbeiros'], 'dias' => $dias,
		'moeda' => $loja['negocio']['moeda'], 'telefone' => $loja['negocio']['telefone'], 'bilhete' => ocapitao_bilhete(),
	);
}

function ocapitao_achar( array $lista, string $id ): ?array {
	foreach ( $lista as $item ) {
		if ( $item['id'] === $id ) {
			return $item;
		}
	}
	return null;
}

/** Horas livres para um pedido, ou WP_Error se o pedido não fizer sentido. */
function ocapitao_horas_do_pedido( string $servico_id, string $barbeiro_id, string $dia ) {
	if ( ! ocapitao_aberto_a_marcacoes() ) {
		return ocapitao_erro( 'As marcações pelo site estão paradas neste momento.', 503 );
	}
	$loja    = ocapitao_loja();
	// O serviço é opcional: quem não escolhe diz na barbearia, e reserva-se meia hora.
	$servico = '' === $servico_id ? array( 'nome' => '', 'minutos' => OCAPITAO_MINUTOS_SEM_SERVICO ) : ocapitao_achar( $loja['servicos'], $servico_id );
	$ids     = array_column( $loja['barbeiros'], 'id' );
	if ( ! $servico || ( '' !== $barbeiro_id && ! in_array( $barbeiro_id, $ids, true ) ) ) {
		return ocapitao_erro( 'Esse serviço ou barbeiro já não está disponível. Atualize a página.', 400 );
	}
	$limite = ( new DateTimeImmutable( 'today', ocapitao_fuso() ) )->modify( '+' . OCAPITAO_DIAS_A_FRENTE . ' day' )->format( 'Y-m-d' );
	if ( ! preg_match( '/^\d{4}-\d{2}-\d{2}$/', $dia ) || $dia > $limite ) {
		return ocapitao_erro( 'Escolha um dia dos próximos ' . OCAPITAO_DIAS_A_FRENTE . '.', 400 );
	}
	$ocupado = ocapitao_ocupado();
	$livres  = ocapitao_horas_livres(
		$loja['negocio'], $dia, $servico['minutos'], '' === $barbeiro_id ? $ids : array( $barbeiro_id ), $ocupado, time() + OCAPITAO_ANTECEDENCIA
	);
	return array( 'servico' => $servico, 'livres' => $livres, 'ocupado' => $ocupado );
}

function ocapitao_api_horas( WP_REST_Request $pedido ) {
	$contas = ocapitao_horas_do_pedido( (string) $pedido['servico'], (string) $pedido['barbeiro'], (string) $pedido['dia'] );
	if ( is_wp_error( $contas ) ) {
		return $contas;
	}
	return array( 'horas' => array_map( fn( $inicio ) => array( 'inicio' => $inicio, 'hora' => ocapitao_hora( $inicio ) ), array_keys( $contas['livres'] ) ) );
}

function ocapitao_api_marcar( WP_REST_Request $pedido ) {
	global $wpdb;
	$texto = fn( string $campo ) => is_scalar( $pedido[ $campo ] ) ? (string) $pedido[ $campo ] : '';

	// O campo "apelido2" está escondido na página: só um robô o preenche.
	if ( '' !== $texto( 'apelido2' ) || ! ocapitao_bilhete_valido( $texto( 'bilhete' ) ) ) {
		return ocapitao_erro( 'Não foi possível confirmar o pedido. Atualize a página e tente outra vez.', 400 );
	}
	$nome     = ocapitao_texto( $texto( 'nome' ), 100 );
	$telefone = ocapitao_telefone( $texto( 'telefone' ) );
	if ( mb_strlen( $nome ) < 2 || preg_match( '~https?:|www\.|[<>@]~i', $nome ) ) {
		return ocapitao_erro( 'Escreva o seu nome.', 400 );
	}
	if ( ! $telefone ) {
		return ocapitao_erro( 'Confirme o número de telefone. Exemplo: 84 123 4567.', 400 );
	}
	$servico_id  = $texto( 'servico' );
	$barbeiro_id = $texto( 'barbeiro' );
	$inicio      = (int) $texto( 'inicio' );

	// Verificar e gravar dentro do mesmo cadeado: duas pessoas não ficam com a mesma hora.
	return ocapitao_com_cadeado( 'agenda', function () use ( $wpdb, $nome, $telefone, $servico_id, $barbeiro_id, $inicio ) {
		$tabela = ocapitao_tabela( 'marcacoes' );
		$marca  = ocapitao_marca( $telefone );
		$origem = ocapitao_origem();

		$repetida = $wpdb->get_row( $wpdb->prepare(
			"SELECT * FROM $tabela WHERE telefone_marca = %s AND inicio = %d AND servico = %s AND estado <> 'recusada'", $marca, $inicio, $servico_id
		) );
		if ( $repetida ) {
			return ocapitao_resumo( $repetida );
		}
		$por_telefone = (int) $wpdb->get_var( $wpdb->prepare(
			"SELECT COUNT(*) FROM $tabela WHERE telefone_marca = %s AND inicio > %d AND estado <> 'recusada'", $marca, time()
		) );
		$por_origem = (int) $wpdb->get_var( $wpdb->prepare( "SELECT COUNT(*) FROM $tabela WHERE origem = %s AND criada > %d", $origem, time() - HOUR_IN_SECONDS ) );
		if ( $por_telefone >= OCAPITAO_MARCACOES_POR_TELEFONE || $por_origem >= OCAPITAO_MARCACOES_POR_HORA ) {
			return ocapitao_erro( 'Já há várias marcações feitas daqui. Para marcar mais, ligue para a barbearia.', 429 );
		}
		$contas = ocapitao_horas_do_pedido( $servico_id, $barbeiro_id, $inicio > 0 ? ocapitao_dia( $inicio ) : '' );
		if ( is_wp_error( $contas ) ) {
			return $contas;
		}
		if ( ! isset( $contas['livres'][ $inicio ] ) ) {
			return ocapitao_erro( 'Essa hora acabou de ser ocupada. Escolha outra.', 409 );
		}
		[ $abre, $fecha ] = ocapitao_janela( ocapitao_loja()['negocio'], ocapitao_dia( $inicio ) );
		$linha = array(
			'id' => wp_generate_uuid4(), 'criada' => time(), 'servico' => $servico_id, 'servico_nome' => $contas['servico']['nome'],
			'barbeiro' => ocapitao_menos_ocupado( $contas['livres'][ $inicio ], $contas['ocupado'], $abre, $fecha ),
			'qualquer' => '' === $barbeiro_id ? 1 : 0, 'inicio' => $inicio, 'fim' => $inicio + $contas['servico']['minutos'] * 60,
			'nome' => $nome, 'telefone' => $telefone, 'telefone_marca' => $marca, 'origem' => $origem, 'estado' => 'pendente',
		);
		if ( ! $wpdb->insert( $tabela, $linha ) ) {
			return ocapitao_erro( 'A marcação não ficou gravada. Tente outra vez.', 500 );
		}
		return ocapitao_resumo( (object) $linha );
	} );
}

function ocapitao_resumo( object $linha ): array {
	$barbeiro = ocapitao_achar( ocapitao_loja()['barbeiros'] ?? array(), $linha->barbeiro );
	return array(
		'servico' => $linha->servico_nome, 'barbeiro' => $barbeiro['nome'] ?? '',
		'dia' => ocapitao_dia( (int) $linha->inicio ), 'hora' => ocapitao_hora( (int) $linha->inicio ),
	);
}

/* ---------------------------------------------------------------- área reservada */

function ocapitao_api_entrar( WP_REST_Request $pedido ) {
	$conta = ocapitao_entrar( (string) $pedido['utilizador'], (string) $pedido['segredo'] );
	return is_wp_error( $conta ) ? $conta : ocapitao_perfil( $conta );
}

function ocapitao_api_sair() {
	ocapitao_sair();
	return array( 'ok' => true );
}

function ocapitao_perfil( object $conta ): array {
	return array(
		'nome' => $conta->nome, 'contas' => 'admin' === $conta->papel, 'agenda' => '' !== $conta->colaborador,
		'hoje' => ocapitao_dia( time() ), 'moeda' => ocapitao_loja()['negocio']['moeda'] ?? 'MT',
		'atualizado' => ocapitao_loja()['recebido_em'] ?? 0,
	);
}

function ocapitao_api_eu() {
	$conta = ocapitao_conta_atual();
	return $conta ? ocapitao_perfil( $conta ) : array( 'nome' => null );
}

/** Início do primeiro dia e fim do último, em segundos. */
function ocapitao_periodo( WP_REST_Request $pedido ) {
	$limites = array();
	foreach ( array( 'de', 'ate' ) as $campo ) {
		$data = DateTimeImmutable::createFromFormat( '!Y-m-d', (string) $pedido[ $campo ], ocapitao_fuso() );
		if ( ! $data || $data->format( 'Y-m-d' ) !== $pedido[ $campo ] ) {
			return ocapitao_erro( 'Escolha datas válidas.', 400 );
		}
		$limites[] = $data;
	}
	if ( $limites[1] < $limites[0] ) {
		return ocapitao_erro( 'A data final é anterior à inicial.', 400 );
	}
	return array( $limites[0]->getTimestamp(), $limites[1]->modify( '+1 day' )->getTimestamp() );
}

/** O barbeiro vem sempre da sessão; não há parâmetro para pedir a agenda de outro. */
function ocapitao_api_agenda( WP_REST_Request $pedido ) {
	global $wpdb;
	$conta = ocapitao_conta_atual();
	if ( ! $conta ) {
		return ocapitao_erro( 'A sessão terminou. Entre outra vez.', 401 );
	}
	if ( '' === $conta->colaborador ) {
		return ocapitao_erro( 'Esta conta não tem agenda.', 403 );
	}
	$periodo = ocapitao_periodo( $pedido );
	if ( is_wp_error( $periodo ) ) {
		return $periodo;
	}
	$linhas = $wpdb->get_results( $wpdb->prepare(
		'SELECT inicio, fim, cliente, servico, estado FROM ' . ocapitao_tabela( 'agenda' ) . ' WHERE barbeiro = %s AND inicio >= %d AND inicio < %d
		UNION ALL SELECT inicio, fim, nome, servico_nome, estado FROM ' . ocapitao_tabela( 'marcacoes' ) . " WHERE estado = 'pendente' AND barbeiro = %s AND inicio >= %d AND inicio < %d
		ORDER BY inicio LIMIT 500",
		$conta->colaborador, $periodo[0], $periodo[1], $conta->colaborador, $periodo[0], $periodo[1]
	) );
	return array( 'marcacoes' => array_map( fn( $l ) => array(
		'dia' => ocapitao_dia( (int) $l->inicio ), 'hora' => ocapitao_hora( (int) $l->inicio ), 'fim' => ocapitao_hora( (int) $l->fim ),
		'cliente' => $l->cliente, 'servico' => $l->servico, 'estado' => $l->estado,
	), $linhas ) );
}

function ocapitao_api_contas( WP_REST_Request $pedido ) {
	global $wpdb;
	$conta = ocapitao_conta_atual();
	if ( ! $conta ) {
		return ocapitao_erro( 'A sessão terminou. Entre outra vez.', 401 );
	}
	if ( 'admin' !== $conta->papel ) {
		return ocapitao_erro( 'Só o administrador vê as contas.', 403 );
	}
	$periodo = ocapitao_periodo( $pedido );
	if ( is_wp_error( $periodo ) ) {
		return $periodo;
	}
	$tabela  = ocapitao_tabela( 'vendas' );
	$onde    = $wpdb->prepare( 'em >= %d AND em < %d', $periodo[0], $periodo[1] );
	$feitas  = "$onde AND estado = 'completed'";
	$resumo  = $wpdb->get_row( "SELECT COUNT(*) vendas, COALESCE(SUM(total),0) total, COALESCE(SUM(desconto),0) desconto, COALESCE(SUM(divida),0) divida FROM $tabela WHERE $feitas", ARRAY_A );
	$metodos = array();
	foreach ( $wpdb->get_col( "SELECT pagamentos FROM $tabela WHERE $feitas" ) as $json ) {
		foreach ( (array) json_decode( $json, true ) as $metodo => $valor ) {
			$metodos[ $metodo ] = ( $metodos[ $metodo ] ?? 0 ) + (int) round( $valor * 100 );
		}
	}
	arsort( $metodos );
	$por_pagina = 50;
	$pagina     = max( 1, (int) $pedido['pagina'] );
	$linhas     = $wpdb->get_results( "SELECT * FROM $tabela WHERE $onde ORDER BY em DESC, id LIMIT " . ( $por_pagina + 1 ) . ' OFFSET ' . ( $pagina - 1 ) * $por_pagina );
	return array(
		'resumo'  => $resumo + array( 'canceladas' => (int) $wpdb->get_var( "SELECT COUNT(*) FROM $tabela WHERE $onde AND estado = 'cancelled'" ) ),
		'areas'   => $wpdb->get_results( "SELECT area, COUNT(*) vendas, SUM(total) total FROM $tabela WHERE $feitas GROUP BY area ORDER BY total DESC" ),
		'metodos' => array_map( fn( $metodo ) => array( 'metodo' => $metodo, 'total' => $metodos[ $metodo ] / 100 ), array_keys( $metodos ) ),
		'vendas'  => array_map( fn( $l ) => array(
			'dia' => ocapitao_dia( (int) $l->em ), 'hora' => ocapitao_hora( (int) $l->em ), 'area' => $l->area, 'estado' => $l->estado,
			'descricao' => $l->descricao, 'vendedor' => $l->vendedor, 'recibo' => $l->recibo, 'total' => $l->total, 'divida' => $l->divida,
			'metodos' => array_keys( (array) json_decode( $l->pagamentos, true ) ),
		), array_slice( $linhas, 0, $por_pagina ) ),
		'mais'       => count( $linhas ) > $por_pagina,
		'atualizado' => ocapitao_loja()['recebido_em'] ?? 0,
	);
}

/* ---------------------------------------------------------------- computador da loja */

function ocapitao_texto( $valor, int $maximo ): string {
	return mb_substr( sanitize_text_field( is_scalar( $valor ) ? (string) $valor : '' ), 0, $maximo );
}

function ocapitao_api_pendentes() {
	global $wpdb;
	$linhas = $wpdb->get_results( 'SELECT id, servico, barbeiro, qualquer, inicio, nome, telefone FROM ' . ocapitao_tabela( 'marcacoes' ) . " WHERE estado = 'pendente' ORDER BY criada LIMIT 100" );
	return array( 'marcacoes' => array_map( fn( $l ) => array(
		'id' => $l->id, 'servico' => $l->servico, 'barbeiro' => $l->barbeiro, 'qualquer' => (bool) $l->qualquer,
		'inicio' => (int) $l->inicio, 'nome' => $l->nome, 'telefone' => $l->telefone,
	), $linhas ) );
}

function ocapitao_api_receber_agenda( WP_REST_Request $pedido ) {
	$dados = $pedido->get_json_params();
	foreach ( array( 'negocio', 'servicos', 'barbeiros', 'ocupado', 'marcacoes', 'contas', 'resultados' ) as $campo ) {
		if ( ! is_array( $dados[ $campo ] ?? null ) ) {
			return ocapitao_erro( "Falta $campo.", 400 );
		}
	}
	$t = 'ocapitao_texto';
	$n = $dados['negocio'];
	$negocio = array(
		'nome' => $t( $n['nome'] ?? '', 120 ), 'morada' => $t( $n['morada'] ?? '', 255 ), 'cidade' => $t( $n['cidade'] ?? '', 80 ),
		'telefone' => $t( $n['telefone'] ?? '', 25 ), 'email' => sanitize_email( $n['email'] ?? '' ), 'moeda' => $t( $n['moeda'] ?? 'MT', 10 ),
		'fuso' => in_array( $n['fuso'] ?? '', timezone_identifiers_list(), true ) ? $n['fuso'] : 'Africa/Maputo',
		'dias_fechados' => array_map( 'intval', (array) ( $n['dias_fechados'] ?? array() ) ), 'passo' => max( 5, (int) ( $n['passo'] ?? 30 ) ),
	);
	foreach ( array( 'abre', 'fecha' ) as $campo ) {
		if ( ! preg_match( '/^([01]\d|2[0-3]):[0-5]\d$/', (string) ( $n[ $campo ] ?? '' ) ) ) {
			return ocapitao_erro( 'Horário inválido.', 400 );
		}
		$negocio[ $campo ] = $n[ $campo ];
	}
	$loja = array(
		'negocio'     => $negocio,
		'servicos'    => array_map( fn( $s ) => array(
			'id' => $t( $s['id'], 36 ), 'categoria' => $t( $s['categoria'], 80 ), 'nome' => $t( $s['nome'], 120 ),
			'minutos' => (int) $s['minutos'], 'preco' => (float) $s['preco'], 'descricao' => $t( $s['descricao'], 300 ),
		), $dados['servicos'] ),
		'barbeiros'   => array_map( fn( $b ) => array( 'id' => $t( $b['id'], 36 ), 'nome' => $t( $b['nome'], 80 ) ), $dados['barbeiros'] ),
		'ocupado'     => array_map( fn( $o ) => array( 'barbeiro' => $t( $o['barbeiro'], 36 ), 'inicio' => (int) $o['inicio'], 'fim' => (int) $o['fim'] ), $dados['ocupado'] ),
		'recebido_em' => time(),
	);

	return ocapitao_com_cadeado( 'agenda', function () use ( $dados, $loja, $t ) {
		global $wpdb;
		$wpdb->query( 'START TRANSACTION' );
		foreach ( $dados['resultados'] as $resultado ) {
			$recusada = 'recusada' === ( $resultado['estado'] ?? '' );
			// Recebida: o nome e o telefone já estão na loja, não precisam de ficar no site.
			$novo = $recusada
				? array( 'estado' => 'recusada', 'motivo' => $t( $resultado['motivo'] ?? '', 200 ) )
				: array( 'estado' => 'recebida', 'nome' => '', 'telefone' => '' );
			$wpdb->update( ocapitao_tabela( 'marcacoes' ), $novo, array( 'id' => (string) ( $resultado['id'] ?? '' ), 'estado' => 'pendente' ) );
		}
		$wpdb->query( 'DELETE FROM ' . ocapitao_tabela( 'agenda' ) );
		foreach ( array_chunk( $dados['marcacoes'], 200 ) as $grupo ) {
			$valores = array();
			foreach ( $grupo as $m ) {
				$valores[] = $wpdb->prepare( '(%s,%s,%d,%d,%s,%s,%s)', $t( $m['id'], 36 ), $t( $m['barbeiro'], 36 ), $m['inicio'], $m['fim'], $t( $m['cliente'], 150 ), $t( $m['servico'], 500 ), $t( $m['estado'], 20 ) );
			}
			$wpdb->query( 'INSERT INTO ' . ocapitao_tabela( 'agenda' ) . ' (id, barbeiro, inicio, fim, cliente, servico, estado) VALUES ' . implode( ',', $valores ) );
		}
		ocapitao_guardar_contas( $dados['contas'] );
		update_option( 'ocapitao_loja', $loja, false );
		// Limpeza: marcações passadas há 30 dias, sessões mortas e falhas antigas.
		$wpdb->query( $wpdb->prepare( 'DELETE FROM ' . ocapitao_tabela( 'marcacoes' ) . " WHERE fim < %d AND estado <> 'pendente'", time() - 30 * DAY_IN_SECONDS ) );
		$wpdb->query( $wpdb->prepare( 'DELETE FROM ' . ocapitao_tabela( 'sessoes' ) . ' WHERE criada < %d', time() - DAY_IN_SECONDS ) );
		$wpdb->query( $wpdb->prepare( 'DELETE FROM ' . ocapitao_tabela( 'tentativas' ) . ' WHERE ultima < %d AND ate < %d', time() - 2 * DAY_IN_SECONDS, time() ) );
		if ( $wpdb->last_error ) {
			$wpdb->query( 'ROLLBACK' );
			wp_cache_delete( 'ocapitao_loja', 'options' );
			return ocapitao_erro( 'Não foi possível gravar a agenda.', 500 );
		}
		$wpdb->query( 'COMMIT' );
		return array( 'ok' => true );
	} );
}

function ocapitao_api_receber_vendas( WP_REST_Request $pedido ) {
	global $wpdb;
	$vendas = $pedido->get_json_params()['vendas'] ?? null;
	if ( ! is_array( $vendas ) || count( $vendas ) > 500 ) {
		return ocapitao_erro( 'Falta a lista de vendas.', 400 );
	}
	$t      = 'ocapitao_texto';
	$tabela = ocapitao_tabela( 'vendas' );
	foreach ( $vendas as $v ) {
		$id = $t( $v['id'] ?? '', 36 );
		if ( ! empty( $v['apagada'] ) ) {
			$feito = $wpdb->delete( $tabela, array( 'id' => $id ) );
		} else {
			$feito = $wpdb->replace( $tabela, array(
				'id' => $id, 'em' => (int) $v['em'], 'area' => $t( $v['area'], 20 ), 'estado' => $t( $v['estado'], 20 ),
				'descricao' => $t( $v['descricao'], 250 ), 'vendedor' => $t( $v['vendedor'], 200 ), 'recibo' => $t( $v['recibo'], 40 ),
				'total' => (string) (float) $v['total'], 'desconto' => (string) (float) $v['desconto'], 'divida' => (string) (float) $v['divida'],
				'pagamentos' => wp_json_encode( (object) array_map( 'floatval', (array) $v['pagamentos'] ) ),
			) );
		}
		if ( false === $feito ) {
			return ocapitao_erro( 'Não foi possível gravar as vendas.', 500 );
		}
	}
	return array( 'ok' => true );
}
