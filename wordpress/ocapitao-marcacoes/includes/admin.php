<?php
defined( 'ABSPATH' ) || exit;

add_action( 'admin_menu', function () {
	add_menu_page( 'O Capitão', 'O Capitão', 'manage_options', 'ocapitao', 'ocapitao_pagina_admin', 'dashicons-calendar-alt', 3 );
} );

add_action( 'admin_post_ocapitao', function () {
	if ( ! current_user_can( 'manage_options' ) ) {
		wp_die( 'Sem permissão.' );
	}
	check_admin_referer( 'ocapitao' );
	$aviso = '';
	if ( 'paginas' === ( $_POST['fazer'] ?? '' ) ) {
		$criadas = ocapitao_criar_paginas( ! empty( $_POST['repor'] ) );
		$aviso   = $criadas ? 'Páginas prontas: ' . implode( ', ', $criadas ) . '.' : 'As páginas já existiam. Nada foi alterado.';
	} elseif ( 'codigo' === ( $_POST['fazer'] ?? '' ) ) {
		$codigo = strtolower( trim( sanitize_text_field( wp_unslash( $_POST['codigo'] ?? '' ) ) ) );
		if ( preg_match( '/^[0-9a-f]{64}$/', $codigo ) ) {
			update_option( 'ocapitao_chave', $codigo, false );
			$aviso = 'Código guardado. Volte ao computador da loja e carregue em Enter.';
		} else {
			$aviso = 'O código tem 64 letras e números. Copie-o outra vez da janela do computador da loja.';
		}
	}
	if ( 'ligacoes' === ( $_POST['fazer'] ?? '' ) ) {
		$novas = array();
		foreach ( array_keys( ocapitao_ligacoes() ) as $campo ) {
			$valor           = trim( sanitize_text_field( wp_unslash( $_POST[ $campo ] ?? '' ) ) );
			$novas[ $campo ] = str_starts_with( $campo, 'mapa_' ) ? $valor : esc_url_raw( $valor, array( 'https' ) );
		}
		if ( $novas['mapa_ponto'] && ! preg_match( '/^-?\d{1,2}(\.\d+)?,\s*-?\d{1,3}(\.\d+)?$/', $novas['mapa_ponto'] ) ) {
			$aviso = 'O ponto no mapa tem de ser latitude e longitude, por exemplo -25.774162,32.591359. Nada foi guardado.';
		} else {
			update_option( 'ocapitao_ligacoes', $novas );
			$aviso = 'Ligações guardadas.';
		}
	}
	if ( 'desligar' === ( $_POST['fazer'] ?? '' ) ) {
		if ( empty( $_POST['certeza'] ) ) {
			$aviso = 'Nada foi apagado. Marque a caixa para confirmar.';
		} else {
			ocapitao_apagar_dados();
			$aviso = 'Computador desligado e dados da loja apagados do site.';
		}
	}
	set_transient( 'ocapitao_aviso_' . get_current_user_id(), $aviso, 60 );
	wp_safe_redirect( admin_url( 'admin.php?page=ocapitao' ) );
	exit;
} );

function ocapitao_pagina_admin(): void {
	global $wpdb;
	$loja      = ocapitao_loja();
	$aviso     = get_transient( 'ocapitao_aviso_' . get_current_user_id() );
	$tabela    = ocapitao_tabela( 'marcacoes' );
	$espera    = (int) $wpdb->get_var( "SELECT COUNT(*) FROM $tabela WHERE estado = 'pendente'" );
	$recusadas = $wpdb->get_results( "SELECT * FROM $tabela WHERE estado = 'recusada' ORDER BY inicio DESC LIMIT 50" );
	$abrir     = '<form method="post" action="' . esc_url( admin_url( 'admin-post.php' ) ) . '"><input type="hidden" name="action" value="ocapitao">' . wp_nonce_field( 'ocapitao', '_wpnonce', true, false );
	echo '<div class="wrap"><h1>O Capitão</h1>';
	if ( $aviso ) {
		echo '<div class="notice notice-info"><p>' . esc_html( $aviso ) . '</p></div>';
	}
	echo '<h2>Computador da loja</h2><p>' . ( empty( $loja['recebido_em'] )
		? 'Ainda não deu sinal. Enquanto não estiver ligado, o site mostra os preços mas não aceita marcações.'
		: 'Último contacto há ' . esc_html( human_time_diff( $loja['recebido_em'] ) ) . '. Marcações por entregar: ' . (int) $espera . '.' ) . '</p>';
	echo $abrir . '<p><label for="codigo">Código de ligação</label><br><input type="text" id="codigo" name="codigo" class="large-text code" autocomplete="off" maxlength="80"></p><button class="button button-primary" name="fazer" value="codigo">Guardar código</button>' // phpcs:ignore
		. ( get_option( 'ocapitao_chave' ) ? '<p class="description">Já existe um computador ligado. Um código novo substitui-o.</p>' : '' ) . '</form>';
	echo '<h2>Redes sociais, revista e mapa</h2><p>O que ficar vazio não aparece no site. Cole os endereços completos, a começar por https://.</p>' . $abrir . '<table class="form-table" role="presentation">'; // phpcs:ignore
	$nomes = array( 'instagram' => 'Instagram', 'facebook' => 'Facebook', 'tiktok' => 'TikTok', 'revista' => 'Revista (página ou PDF)', 'revista_capa' => 'Capa da revista (imagem)', 'mapa_texto' => 'Localização, como aparece escrita', 'mapa_ponto' => 'Ponto no mapa (latitude, longitude)' );
	foreach ( ocapitao_ligacoes() as $campo => $valor ) {
		echo '<tr><th><label for="' . esc_attr( $campo ) . '">' . esc_html( $nomes[ $campo ] ?? $campo ) . '</label></th><td><input class="regular-text" id="' . esc_attr( $campo ) . '" name="' . esc_attr( $campo ) . '" value="' . esc_attr( $valor ) . '"></td></tr>';
	}
	echo '</table><button class="button button-primary" name="fazer" value="ligacoes">Guardar ligações</button></form>';
	echo '<h2>Páginas</h2><p>Cria as páginas Início, Marcar hora e Entrada da equipa, se ainda não existirem. Depois edite-as no Elementor.</p>' . $abrir . '<p><label><input type="checkbox" name="repor" value="1"> Repor também o desenho das que já existem (perde o que editou no Elementor)</label></p><button class="button" name="fazer" value="paginas">Criar páginas</button></form>'; // phpcs:ignore
	if ( get_option( 'ocapitao_chave' ) ) {
		echo '<h2>Desligar a loja</h2><p>Apaga do site a agenda, as vendas, as contas da equipa e as marcações ainda por entregar. O computador da loja não perde nada.</p>' . $abrir . '<p><label><input type="checkbox" name="certeza" value="1"> Quero desligar e apagar estes dados do site</label></p><button class="button" name="fazer" value="desligar">Desligar a loja</button></form>'; // phpcs:ignore
	}
	if ( $recusadas ) {
		echo '<h2>Marcações que a loja não conseguiu aceitar</h2><p>Estes clientes precisam de ser contactados.</p><table class="widefat striped"><thead><tr><th>Dia e hora</th><th>Cliente</th><th>Telefone</th><th>Serviço</th><th>Motivo</th></tr></thead><tbody>';
		foreach ( $recusadas as $r ) {
			echo '<tr><td>' . esc_html( ocapitao_dia( (int) $r->inicio ) . ' ' . ocapitao_hora( (int) $r->inicio ) ) . '</td><td>' . esc_html( $r->nome ) . '</td><td>' . esc_html( $r->telefone ) . '</td><td>' . esc_html( $r->servico_nome ) . '</td><td>' . esc_html( $r->motivo ) . '</td></tr>';
		}
		echo '</tbody></table>';
	}
	echo '</div>';
}
