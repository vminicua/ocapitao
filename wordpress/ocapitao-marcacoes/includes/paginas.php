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

function ocapitao_paragrafo( string $texto, int $tamanho = 20 ): array {
	return ocapitao_widget( 'text-editor', array(
		'editor' => "<p>$texto</p>", 'text_color' => '#000000',
		'typography_typography' => 'custom', 'typography_font_family' => 'Barlow OC', 'typography_font_weight' => '400',
		'typography_font_size' => ocapitao_medida( $tamanho ), 'typography_line_height' => ocapitao_medida( 1.5, 'em' ),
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
	$abertura = ocapitao_caixa( array(
		'content_width' => 'boxed', 'boxed_width' => ocapitao_medida( 1120 ), 'css_classes' => 'ocap-abertura',
		'background_background' => 'classic', 'background_color' => '#FFCC00', 'overflow' => 'hidden',
		'flex_direction' => 'row', 'flex_direction_mobile' => 'column', 'flex_align_items' => 'center',
		'padding' => ocapitao_margens( 72, 24, 72 ), 'padding_mobile' => ocapitao_margens( 40, 20, 0 ),
	), array(
		ocapitao_caixa( array( 'content_width' => 'full', 'width' => ocapitao_medida( 56, '%' ), 'width_mobile' => ocapitao_medida( 100, '%' ), 'flex_direction' => 'column', 'flex_gap' => array( 'unit' => 'px', 'size' => 24, 'column' => '24', 'row' => '24' ), 'padding' => ocapitao_margens( 0, 0, 0 ) ), array(
			ocapitao_titulo( 'Corte, barba e tranças com hora marcada', 'h1', 92, 54 ),
			ocapitao_paragrafo( 'Escolha o serviço, o barbeiro e a hora. Paga na barbearia.', 22 ),
			ocapitao_widget( 'button', array(
				'text' => 'Marcar hora', 'link' => array( 'url' => '/marcar/', 'is_external' => '', 'nofollow' => '' ), 'background_color' => '#000000', 'button_text_color' => '#FFFFFF',
				'button_background_hover_color' => '#184EFF', 'typography_typography' => 'custom', 'typography_font_family' => 'Barlow OC', 'typography_font_weight' => '600', 'typography_font_size' => ocapitao_medida( 20 ),
				'border_radius' => array( 'unit' => 'px', 'top' => '4', 'right' => '4', 'bottom' => '4', 'left' => '4', 'isLinked' => true ), 'text_padding' => ocapitao_margens( 18, 32, 18 ),
			) ),
		), true ),
		ocapitao_caixa( array( 'content_width' => 'full', 'width' => ocapitao_medida( 44, '%' ), 'width_mobile' => ocapitao_medida( 100, '%' ), 'css_classes' => 'ocap-abertura__selo', 'padding' => ocapitao_margens( 0, 0, 0 ) ), array( ocapitao_widget( 'ocapitao-selo' ) ), true ),
	) );
	return array(
		'inicio' => array( 'Início', array(
			$topo, $abertura,
			ocapitao_seccao( array( ocapitao_titulo( 'Preços', 'h2', 64, 44 ), ocapitao_widget( 'ocapitao-precario' ) ), array( '_element_id' => 'precos' ) ),
			ocapitao_seccao( array( ocapitao_titulo( 'Onde estamos', 'h2', 64, 44 ), ocapitao_widget( 'ocapitao-contactos' ) ), array( '_element_id' => 'contactos', 'background_background' => 'classic', 'background_color' => '#F1F1EF' ) ),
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

/** Cria as páginas que faltam. Não mexe nas que já existem, para não desfazer edições. */
function ocapitao_criar_paginas(): array {
	$criadas = array();
	foreach ( ocapitao_desenho_das_paginas() as $caminho => [ $titulo, $dados ] ) {
		if ( get_page_by_path( $caminho ) ) {
			continue;
		}
		$id = wp_insert_post( array( 'post_type' => 'page', 'post_status' => 'publish', 'post_name' => $caminho, 'post_title' => $titulo, 'comment_status' => 'closed' ), true );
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
