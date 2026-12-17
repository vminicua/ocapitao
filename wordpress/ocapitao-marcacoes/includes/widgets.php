<?php
defined( 'ABSPATH' ) || exit;

/** Cada peça do site é um widget do Elementor, na categoria "O Capitão". */
abstract class Ocapitao_Widget extends \Elementor\Widget_Base {
	const PECA   = '';
	const TITULO = '';
	const ICONE  = 'eicon-posts-list';

	public function get_name() {
		return 'ocapitao-' . static::PECA;
	}
	public function get_title() {
		return static::TITULO;
	}
	public function get_icon() {
		return static::ICONE;
	}
	public function get_categories() {
		return array( 'ocapitao' );
	}
	protected function is_dynamic_content(): bool {
		return true;
	}
	protected function render() {
		echo ocapitao_peca( static::PECA ); // phpcs:ignore -- cada peça escapa o seu conteúdo
	}
}

class Ocapitao_Widget_Topo extends Ocapitao_Widget {
	const PECA = 'topo', TITULO = 'O Capitão: topo', ICONE = 'eicon-header';
}
class Ocapitao_Widget_Selo extends Ocapitao_Widget {
	const PECA = 'selo', TITULO = 'O Capitão: selo', ICONE = 'eicon-logo';
}
class Ocapitao_Widget_Precario extends Ocapitao_Widget {
	const PECA = 'precario', TITULO = 'O Capitão: preços', ICONE = 'eicon-price-list';
}
class Ocapitao_Widget_Marcar extends Ocapitao_Widget {
	const PECA = 'marcar', TITULO = 'O Capitão: marcar hora', ICONE = 'eicon-calendar';
	public function get_script_depends() {
		return array( 'ocapitao-marcar' );
	}
}
class Ocapitao_Widget_Livres extends Ocapitao_Widget {
	const PECA = 'livres', TITULO = 'O Capitão: próximas horas livres', ICONE = 'eicon-clock-o';
}
class Ocapitao_Widget_Revista extends Ocapitao_Widget {
	const PECA = 'revista', TITULO = 'O Capitão: revista', ICONE = 'eicon-image-box';
}
class Ocapitao_Widget_Contactos extends Ocapitao_Widget {
	const PECA = 'contactos', TITULO = 'O Capitão: mapa e contactos', ICONE = 'eicon-map-pin';
}
class Ocapitao_Widget_Area extends Ocapitao_Widget {
	const PECA = 'area', TITULO = 'O Capitão: entrada da equipa', ICONE = 'eicon-lock-user';
	public function get_script_depends() {
		return array( 'ocapitao-area' );
	}
}
class Ocapitao_Widget_Rodape extends Ocapitao_Widget {
	const PECA = 'rodape', TITULO = 'O Capitão: rodapé', ICONE = 'eicon-footer';
}

function ocapitao_registar_widgets( $gestor ): void {
	foreach ( array( 'Topo', 'Selo', 'Precario', 'Marcar', 'Livres', 'Revista', 'Contactos', 'Area', 'Rodape' ) as $nome ) {
		$classe = "Ocapitao_Widget_$nome";
		$gestor->register( new $classe() );
	}
}
