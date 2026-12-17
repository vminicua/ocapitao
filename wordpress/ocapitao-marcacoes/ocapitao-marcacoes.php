<?php
/**
 * Plugin Name: O Capitão: marcações
 * Description: Marcações online, preçário e área reservada da barbearia O Capitão, ligados ao sistema da loja.
 * Version: 1.1.0
 * Requires PHP: 8.1
 * Author: O Capitão
 * License: GPL-2.0-or-later
 */

defined( 'ABSPATH' ) || exit;

define( 'OCAPITAO_VERSAO', '1.1.0' );
define( 'OCAPITAO_PASTA', plugin_dir_path( __FILE__ ) );
define( 'OCAPITAO_URL', plugin_dir_url( __FILE__ ) );

require OCAPITAO_PASTA . 'includes/horarios.php';
require OCAPITAO_PASTA . 'includes/dados.php';
require OCAPITAO_PASTA . 'includes/acesso.php';
require OCAPITAO_PASTA . 'includes/api.php';
require OCAPITAO_PASTA . 'includes/visual.php';
require OCAPITAO_PASTA . 'includes/paginas.php';
require OCAPITAO_PASTA . 'includes/admin.php';

register_activation_hook( __FILE__, 'ocapitao_instalar' );
add_action( 'plugins_loaded', function () {
	if ( get_option( 'ocapitao_versao' ) !== OCAPITAO_VERSAO ) {
		ocapitao_instalar();
	}
} );

add_action( 'elementor/elements/categories_registered', function ( $gestor ) {
	$gestor->add_category( 'ocapitao', array( 'title' => 'O Capitão' ) );
} );
add_action( 'elementor/widgets/register', function ( $gestor ) {
	require_once OCAPITAO_PASTA . 'includes/widgets.php';
	ocapitao_registar_widgets( $gestor );
} );

// O site mostra contas e recebe PIN: nunca em HTTP simples.
add_action( 'template_redirect', function () {
	if ( ! ocapitao_ligacao_segura() ) {
		wp_safe_redirect( home_url( $_SERVER['REQUEST_URI'] ?? '/', 'https' ), 301 );
		exit;
	}
	if ( is_ssl() ) {
		header( 'Strict-Transport-Security: max-age=15552000' );
	}
	header( 'X-Frame-Options: SAMEORIGIN' );
	header( 'X-Content-Type-Options: nosniff' );
	header( 'Referrer-Policy: strict-origin-when-cross-origin' );
}, 1 );

// Não revelar os nomes de utilizador do WordPress nem aceitar logins por XML-RPC.
add_filter( 'xmlrpc_enabled', '__return_false' );
add_action( 'template_redirect', function () {
	if ( is_author() || isset( $_GET['author'] ) ) {
		wp_safe_redirect( home_url( '/' ), 302 );
		exit;
	}
}, 2 );
add_filter( 'wp_sitemaps_add_provider', fn( $origem, $nome ) => 'users' === $nome ? false : $origem, 10, 2 );
add_filter( 'oembed_response_data', function ( $dados ) {
	unset( $dados['author_name'], $dados['author_url'] );
	return $dados;
} );
add_filter( 'rest_endpoints', function ( $rotas ) {
	if ( ! is_user_logged_in() ) {
		foreach ( array_keys( $rotas ) as $rota ) {
			if ( str_starts_with( $rota, '/wp/v2/users' ) ) {
				unset( $rotas[ $rota ] );
			}
		}
	}
	return $rotas;
} );
