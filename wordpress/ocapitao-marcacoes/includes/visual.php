<?php
defined( 'ABSPATH' ) || exit;

add_action( 'wp_enqueue_scripts', 'ocapitao_registar_ficheiros' );
add_action( 'elementor/editor/after_enqueue_styles', 'ocapitao_registar_ficheiros' );
function ocapitao_registar_ficheiros(): void {
	$versao = fn( $f ) => OCAPITAO_VERSAO . '.' . filemtime( OCAPITAO_PASTA . $f );
	wp_enqueue_style( 'ocapitao', OCAPITAO_URL . 'assets/site.css', array(), $versao( 'assets/site.css' ) );
	foreach ( array( 'marcar', 'area' ) as $nome ) {
		wp_register_script( "ocapitao-$nome", OCAPITAO_URL . "assets/$nome.js", array(), $versao( "assets/$nome.js" ), array( 'strategy' => 'defer', 'in_footer' => true ) );
		wp_localize_script( "ocapitao-$nome", 'OCAPITAO', array( 'api' => esc_url_raw( rest_url( OCAPITAO_API . '/' ) ) ) );
	}
}

// As letras vêm deste servidor, não do Google.
add_filter( 'elementor/fonts/additional_fonts', fn( $letras ) => $letras + array( 'Barlow Condensed OC' => 'system', 'Barlow OC' => 'system' ) );

foreach ( array( 'topo', 'selo', 'precario', 'marcar', 'contactos', 'area', 'rodape' ) as $ocapitao_peca ) {
	add_shortcode( "ocapitao_$ocapitao_peca", fn( $opcoes ) => ocapitao_peca( $ocapitao_peca, (array) $opcoes ) );
}

function ocapitao_peca( string $nome, array $opcoes = array() ): string {
	ob_start();
	call_user_func( "ocapitao_ver_$nome", $opcoes );
	return ob_get_clean();
}

function ocapitao_preco( float $valor ): string {
	return number_format( $valor, floor( $valor ) === $valor ? 0 : 2, ',', ' ' ) . ' ' . ( ocapitao_loja()['negocio']['moeda'] ?? 'MT' );
}

function ocapitao_ver_topo(): void {
	$aqui = is_page( 'marcar' );
	?>
	<header class="ocap-topo">
		<div class="ocap-topo__linha">
			<a class="ocap-topo__marca" href="/"><img src="<?php echo esc_url( OCAPITAO_URL . 'assets/selo.svg' ); ?>" width="46" height="46" alt=""><span>O Capitão</span></a>
			<nav aria-label="Principal">
				<a href="/#precos">Preços</a>
				<a href="/#contactos" class="ocap-topo__extra">Onde estamos</a>
				<?php if ( ! $aqui ) : ?><a href="/marcar/" class="ocap-botao ocap-botao--pequeno">Marcar hora</a><?php endif; ?>
			</nav>
		</div>
	</header>
	<?php
}

function ocapitao_ver_selo(): void {
	// O ficheiro é nosso e vai embutido para o anel poder rodar.
	echo '<div class="ocap-selo" role="img" aria-label="Logótipo da barbearia O Capitão">' . file_get_contents( OCAPITAO_PASTA . 'assets/selo.svg' ) . '</div>'; // phpcs:ignore
}

function ocapitao_ver_precario(): void {
	$grupos = array();
	foreach ( ocapitao_servicos() as $servico ) {
		$grupos[ $servico['categoria'] ][] = $servico;
	}
	$marcar = ocapitao_aberto_a_marcacoes();
	echo '<div class="ocap-precos">';
	foreach ( $grupos as $categoria => $servicos ) {
		echo '<section class="ocap-precos__grupo"><h3>' . esc_html( $categoria ) . '</h3><ul>';
		foreach ( $servicos as $s ) {
			$texto = '<span class="ocap-precos__nome">' . esc_html( $s['nome'] ) . ( $s['descricao'] ? '<small>' . esc_html( $s['descricao'] ) . '</small>' : '' )
				. '</span><span class="ocap-precos__valor">' . esc_html( ocapitao_preco( (float) $s['preco'] ) ) . '</span>';
			echo '<li>' . ( $marcar && $s['id']
				? '<a href="' . esc_url( '/marcar/?servico=' . rawurlencode( $s['id'] ) ) . '" title="Marcar ' . esc_attr( $s['nome'] ) . '">' . $texto . '</a>' // phpcs:ignore
				: "<div>$texto</div>" ) . '</li>'; // phpcs:ignore
		}
		echo '</ul></section>';
	}
	echo '</div>';
}

/** "Segunda a sábado, das 8:00 às 20:00", a partir dos dias em que a casa fecha. */
function ocapitao_horario(): array {
	$n = ocapitao_loja()['negocio'] ?? null;
	if ( ! $n ) {
		return array();
	}
	$nomes    = array( 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo' );
	$hora     = fn( $h ) => ltrim( substr( $h, 0, 2 ), '0' ) . ( '00' === substr( $h, 3 ) ? 'h' : 'h' . substr( $h, 3 ) );
	$horas    = 'das ' . ( ltrim( $n['abre'], '0' ) ? $hora( $n['abre'] ) : 'meia-noite' ) . ' às ' . ( '00:00' === $n['fecha'] ? '24h' : $hora( $n['fecha'] ) );
	$fechados = array_values( array_intersect( range( 0, 6 ), $n['dias_fechados'] ) );
	if ( 7 === count( $fechados ) ) {
		return array();
	}
	$linhas = array( ( $fechados ? 'Aberto ' : 'Todos os dias, ' ) . $horas );
	if ( $fechados ) {
		$lista    = array_map( fn( $d ) => $nomes[ $d ], $fechados );
		$ultimo   = array_pop( $lista );
		$linhas[] = 'Fechado: ' . ( $lista ? implode( ', ', $lista ) . ' e ' : '' ) . $ultimo;
	}
	return $linhas;
}

function ocapitao_ver_contactos(): void {
	$n     = ocapitao_loja()['negocio'] ?? array();
	$linhas = array();
	if ( $horario = ocapitao_horario() ) {
		$linhas['Horário'] = implode( '<br>', array_map( 'esc_html', $horario ) );
	}
	$morada = implode( ', ', array_filter( array( $n['morada'] ?? '', $n['cidade'] ?? '' ) ) );
	if ( $morada ) {
		$linhas['Morada'] = esc_html( $morada ) . '<br><a target="_blank" rel="noopener" href="' . esc_url( 'https://www.google.com/maps/search/?api=1&query=' . rawurlencode( "O Capitão, $morada" ) ) . '">Ver no mapa</a>';
	}
	if ( $telefone = ocapitao_telefone( $n['telefone'] ?? '' ) ) {
		$linhas['Telefone'] = '<a href="tel:' . esc_attr( $telefone ) . '">' . esc_html( $n['telefone'] ) . '</a><br><a target="_blank" rel="noopener" href="' . esc_url( 'https://wa.me/' . ltrim( $telefone, '+' ) ) . '">Escrever no WhatsApp</a>';
	}
	if ( ! $linhas ) {
		// Só quem gere o site vê que falta alguma coisa.
		if ( current_user_can( 'edit_pages' ) ) {
			echo '<p class="ocap-aviso">O horário, a morada e o telefone aparecem aqui quando o computador da loja for ligado.</p>';
		}
		return;
	}
	echo '<dl class="ocap-contactos">';
	foreach ( $linhas as $titulo => $html ) {
		echo '<div><dt>' . esc_html( $titulo ) . "</dt><dd>$html</dd></div>"; // phpcs:ignore -- já escapado acima
	}
	echo '</dl>';
}

function ocapitao_ver_marcar(): void {
	wp_enqueue_script( 'ocapitao-marcar' );
	?>
	<div class="ocap-marcar" id="ocap-marcar">
		<p class="ocap-espera" role="status">A abrir a agenda…</p>
		<noscript><p>Para marcar pelo site é preciso ter o JavaScript ligado. Também pode marcar por telefone.</p></noscript>
	</div>
	<?php
}

function ocapitao_ver_area(): void {
	wp_enqueue_script( 'ocapitao-area' );
	echo '<div class="ocap-area" id="ocap-area"><p class="ocap-espera" role="status">Um momento…</p></div>';
}

function ocapitao_ver_rodape(): void {
	echo '<footer class="ocap-rodape"><p>O Capitão Barbershop</p><a href="/area/" rel="nofollow">Entrada da equipa</a></footer>';
}
