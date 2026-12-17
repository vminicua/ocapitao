<?php
defined( 'ABSPATH' ) || exit;

/** Monta as páginas em Elementor. Depois de criadas, editam-se no Elementor como quaisquer outras. */

function ocapitao_id(): string {
	return substr( bin2hex( random_bytes( 4 ) ), 0, 7 );
}

function ocapitao_caixa( array $definicoes, array $filhos, bool $dentro = false ): array {
	return array( 'id' => ocapitao_id(), 'elType' => 'container', 'isInner' => $dentro, 'settings' => $definicoes, 'elements' => $filhos );
}

function ocapitao_widget( string $tipo, array $definicoes = array() ): array {
	return array( 'id' => ocapitao_id(), 'elType' => 'widget', 'widgetType' => $tipo, 'isInner' => false, 'settings' => (object) $definicoes, 'elements' => array() );
}

function ocapitao_medida( float $tamanho, string $unidade = 'px' ): array {
	return array( 'unit' => $unidade, 'size' => $tamanho, 'sizes' => array() );
}

function ocapitao_margens( int $cima, int $lado, int $baixo ): array {
	return array( 'unit' => 'px', 'top' => "$cima", 'right' => "$lado", 'bottom' => "$baixo", 'left' => "$lado", 'isLinked' => false );
}

function ocapitao_titulo( string $texto, string $nivel, int $grande, int $pequeno, string $cor = '#000000' ): array {
	return ocapitao_widget( 'heading', array(
		'title' => $texto, 'header_size' => $nivel, 'title_color' => $cor,
		'typography_typography' => 'custom', 'typography_font_family' => 'Barlow Condensed OC', 'typography_font_weight' => '700',
		'typography_font_size' => ocapitao_medida( $grande ), 'typography_font_size_mobile' => ocapitao_medida( $pequeno ),
		'typography_line_height' => ocapitao_medida( 0.98, 'em' ),
	) );
}

function ocapitao_inteira( string $widget, array $mais = array() ): array {
	return ocapitao_caixa( $mais + array( 'content_width' => 'full', 'padding' => ocapitao_margens( 0, 0, 0 ) ), array( ocapitao_widget( $widget ) ) );
}

function ocapitao_seccao( array $filhos, array $mais = array() ): array {
	return ocapitao_caixa( $mais + array(
		'content_width' => 'boxed', 'boxed_width' => ocapitao_medida( 1120 ), 'flex_direction' => 'column', 'flex_gap' => array( 'unit' => 'px', 'size' => 36, 'column' => '36', 'row' => '36' ),
		'padding' => ocapitao_margens( 88, 24, 88 ), 'padding_mobile' => ocapitao_margens( 56, 20, 56 ),
	), $filhos );
}

function ocapitao_desenho_das_paginas(): array {
	$topo   = ocapitao_inteira( 'ocapitao-topo' );
	$rodape = ocapitao_inteira( 'ocapitao-rodape' );
	$sem      = ocapitao_margens( 0, 0, 0 );
	$abertura = ocapitao_caixa( array(
		'content_width' => 'boxed', 'boxed_width' => ocapitao_medida( 1120 ), 'css_classes' => 'ocap-abertura',
		'background_background' => 'classic', 'background_color' => '#000000',
		'flex_direction' => 'row', 'flex_direction_mobile' => 'column', 'flex_align_items' => 'center', 'flex_justify_content' => 'space-between',
		'padding' => ocapitao_margens( 64, 24, 80 ), 'padding_mobile' => ocapitao_margens( 36, 20, 48 ),
	), array(
		ocapitao_caixa( array( 'content_width' => 'full', 'width' => ocapitao_medida( 56, '%' ), 'width_mobile' => ocapitao_medida( 100, '%' ), 'flex_direction' => 'column', 'flex_gap' => array( 'unit' => 'px', 'size' => 28, 'column' => '28', 'row' => '28' ), 'padding' => $sem ), array(
			ocapitao_titulo( 'Corte, barba e tranças com hora marcada', 'h1', 84, 50, '#FFFFFF' ),
			ocapitao_widget( 'ocapitao-livres' ),
		), true ),
		ocapitao_caixa( array( 'content_width' => 'full', 'width' => ocapitao_medida( 38, '%' ), 'width_mobile' => ocapitao_medida( 100, '%' ), 'css_classes' => 'ocap-abertura__selo', 'padding' => $sem ), array( ocapitao_widget( 'ocapitao-selo' ) ), true ),
	) );
	return array(
		'inicio' => array( 'Início', array(
			$topo, $abertura,
			ocapitao_seccao( array( ocapitao_titulo( 'Preços', 'h2', 64, 44 ), ocapitao_widget( 'ocapitao-precario' ) ), array( '_element_id' => 'precos' ) ),
			ocapitao_inteira( 'ocapitao-revista', array( '_element_id' => 'revista' ) ),
			ocapitao_inteira( 'ocapitao-contactos', array( '_element_id' => 'contactos' ) ),
			$rodape,
		) ),
		'marcar' => array( 'Marcar hora', array(
			$topo, ocapitao_seccao( array( ocapitao_titulo( 'Marcar hora', 'h1', 64, 44 ), ocapitao_widget( 'ocapitao-marcar' ) ), array( 'padding' => ocapitao_margens( 48, 24, 96 ) ) ), $rodape,
		) ),
		'area' => array( 'Entrada da equipa', array(
			$topo, ocapitao_seccao( array( ocapitao_widget( 'ocapitao-area' ) ), array( 'padding' => ocapitao_margens( 48, 24, 96 ) ) ), $rodape,
		) ),
	);
}

/** Cria as páginas que faltam. Só repõe o desenho das que já existem se isso for pedido. */
function ocapitao_criar_paginas( bool $repor = false ): array {
	$criadas = array();
	foreach ( ocapitao_desenho_das_paginas() as $caminho => [ $titulo, $dados ] ) {
		$pagina = get_page_by_path( $caminho );
		if ( $pagina && ! $repor ) {
			continue;
		}
		$id = $pagina ? $pagina->ID : wp_insert_post( array( 'post_type' => 'page', 'post_status' => 'publish', 'post_name' => $caminho, 'post_title' => $titulo, 'comment_status' => 'closed' ), true );
		if ( is_wp_error( $id ) ) {
			continue;
		}
		update_post_meta( $id, '_wp_page_template', 'elementor_canvas' );
		update_post_meta( $id, '_elementor_edit_mode', 'builder' );
		update_post_meta( $id, '_elementor_template_type', 'wp-page' );
		update_post_meta( $id, '_elementor_version', defined( 'ELEMENTOR_VERSION' ) ? ELEMENTOR_VERSION : '3.0.0' );
		update_post_meta( $id, '_elementor_data', wp_slash( wp_json_encode( $dados ) ) );
		$criadas[] = $titulo;
	}
	if ( $inicio = get_page_by_path( 'inicio' ) ) {
		update_option( 'show_on_front', 'page' );
		update_option( 'page_on_front', $inicio->ID );
	}
	if ( get_option( 'permalink_structure' ) !== '/%postname%/' ) {
		global $wp_rewrite;
		$wp_rewrite->set_permalink_structure( '/%postname%/' );
	}
	flush_rewrite_rules();
	update_option( 'elementor_google_font', '0' );
	update_option( 'timezone_string', 'Africa/Maputo' );
	if ( class_exists( '\Elementor\Plugin' ) ) {
		\Elementor\Plugin::$instance->files_manager->clear_cache();
	}
	return $criadas;
}

// A entrada da equipa não interessa aos motores de busca.
add_filter( 'wp_robots', fn( $robots ) => is_page( 'area' ) ? array( 'noindex' => true, 'nofollow' => true ) : $robots );
