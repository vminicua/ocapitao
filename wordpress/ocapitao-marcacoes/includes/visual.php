<?php
defined( 'ABSPATH' ) || exit;

// Depois do tema, que traz cores próprias para botões e campos.
add_action( 'wp_enqueue_scripts', 'ocapitao_registar_ficheiros', 100 );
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

foreach ( array( 'topo', 'selo', 'precario', 'marcar', 'livres', 'revista', 'contactos', 'area', 'rodape' ) as $ocapitao_peca ) {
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
			<a class="ocap-topo__marca" href="/"><img src="<?php echo esc_url( OCAPITAO_URL . 'assets/selo.svg' ); ?>" width="48" height="48" alt=""><span>O Capitão</span></a>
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
		// Uma nota igual em todos ("Sem mechas.") diz-se uma vez, por baixo do título.
		$notas = array_unique( array_column( $servicos, 'descricao' ) );
		$comum = 1 === count( $notas ) && count( $servicos ) > 1 ? (string) reset( $notas ) : '';
		echo '<section class="ocap-precos__grupo"><h3>' . esc_html( $categoria ) . '</h3>' . ( $comum ? '<p>' . esc_html( $comum ) . '</p>' : '' ) . '<ul>';
		foreach ( $servicos as $s ) {
			$s['descricao'] = $comum ? '' : $s['descricao'];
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

/** Horas livres mesmo à entrada: um toque e a marcação já vai com a hora escolhida. */
function ocapitao_ver_livres(): void {
	$proximas = ocapitao_proximas_horas( 6 );
	if ( ! $proximas ) {
		echo '<p class="ocap-livres__so"><a class="ocap-botao ocap-botao--amarelo" href="/marcar/">Marcar hora</a></p>';
		return;
	}
	$semana = array( 'domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado' );
	$quando = array( 'hoje', 'amanhã' )[ $proximas['daqui_a'] ] ?? $semana[ (int) gmdate( 'w', strtotime( $proximas['dia'] . ' UTC' ) ) ] . ', dia ' . (int) substr( $proximas['dia'], 8 );
	echo '<div class="ocap-livres"><h2>Horas livres ' . esc_html( $quando ) . '</h2><div class="ocap-livres__horas">';
	foreach ( $proximas['horas'] as $inicio ) {
		echo '<a href="' . esc_url( "/marcar/?dia={$proximas['dia']}&inicio=$inicio" ) . '">' . esc_html( ocapitao_hora( $inicio ) ) . '</a>';
	}
	echo '</div><a class="ocap-livres__mais" href="/marcar/">Escolher outro dia</a></div>';
}

function ocapitao_ver_revista(): void {
	$l = ocapitao_ligacoes();
	if ( ! $l['revista'] ) {
		if ( current_user_can( 'edit_pages' ) ) {
			echo '<p>A revista aparece aqui depois de colar a ligação no menu O Capitão. Os visitantes não veem esta nota.</p>';
		}
		return;
	}
	echo '<div class="ocap-revista">' . ( $l['revista_capa'] ? '<a href="' . esc_url( $l['revista'] ) . '" target="_blank" rel="noopener"><img src="' . esc_url( $l['revista_capa'] ) . '" alt="Capa da revista O Capitão" loading="lazy"></a>' : '' )
		. '<div><h2>A nossa revista</h2><a class="ocap-botao" href="' . esc_url( $l['revista'] ) . '" target="_blank" rel="noopener">Ler a revista</a></div></div>';
}

function ocapitao_ver_contactos(): void {
	$n      = ocapitao_loja()['negocio'] ?? array();
	$l      = ocapitao_ligacoes();
	$ir     = 'https://www.google.com/maps/dir/?api=1&destination=' . rawurlencode( $l['mapa_ponto'] );
	$linhas = array();
	$morada = implode( ', ', array_filter( array( $n['morada'] ?? '', $n['cidade'] ?? '' ) ) );
	$local  = implode( '<br>', array_map( 'esc_html', array_filter( array( $morada, $l['mapa_texto'] ) ) ) );
	if ( $local ) {
		$linhas['Morada'] = $local;
	}
	if ( $horario = ocapitao_horario() ) {
		$linhas['Horário'] = implode( '<br>', array_map( 'esc_html', $horario ) );
	}
	if ( $telefone = ocapitao_telefone( $n['telefone'] ?? '' ) ) {
		$linhas['Telefone'] = '<a href="tel:' . esc_attr( $telefone ) . '">' . esc_html( trim( chunk_split( str_replace( '+258', '', $telefone ), 3, ' ' ) ) ) . '</a><br><a target="_blank" rel="noopener" href="' . esc_url( 'https://wa.me/' . ltrim( $telefone, '+' ) ) . '">Escrever no WhatsApp</a>';
	}
	echo '<div class="ocap-local">';
	if ( $l['mapa_ponto'] ) {
		echo '<iframe title="Mapa com a localização da barbearia" loading="lazy" referrerpolicy="no-referrer-when-downgrade" src="' . esc_url( 'https://maps.google.com/maps?q=' . rawurlencode( $l['mapa_ponto'] ) . '&z=16&hl=pt-PT&output=embed' ) . '"></iframe>';
	}
	echo '<div class="ocap-local__dados"><h2>Onde estamos</h2><dl class="ocap-contactos">';
	foreach ( $linhas as $titulo => $html ) {
		echo '<div><dt>' . esc_html( $titulo ) . "</dt><dd>$html</dd></div>"; // phpcs:ignore -- já escapado acima
	}
	echo '</dl>' . ( $l['mapa_ponto'] ? '<a class="ocap-botao ocap-botao--amarelo" target="_blank" rel="noopener" href="' . esc_url( $ir ) . '">Como chegar</a>' : '' ) . '</div></div>';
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

function ocapitao_redes(): string {
	$desenhos = array(
		'instagram' => array( 'Instagram', '<rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4.2" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.2" cy="6.8" r="1.3" fill="currentColor"/>' ),
		'facebook'  => array( 'Facebook', '<path fill="currentColor" d="M13.5 22v-9h3l.5-3.5h-3.5V7.3c0-1 .3-1.7 1.7-1.7H17V2.4c-.3 0-1.4-.1-2.6-.1-2.6 0-4.4 1.6-4.4 4.5v2.7H7V13h3v9z"/>' ),
		'tiktok'    => array( 'TikTok', '<path fill="currentColor" d="M16 2h-3.4v13.6a2.9 2.9 0 1 1-2.9-2.9c.3 0 .6 0 .9.1V9.3a6.4 6.4 0 1 0 5.4 6.3V8.7a7.7 7.7 0 0 0 4.5 1.4V6.6A4.6 4.6 0 0 1 16 2z"/>' ),
	);
	$html = '';
	foreach ( $desenhos as $rede => [ $nome, $desenho ] ) {
		if ( $url = ocapitao_ligacoes()[ $rede ] ) {
			$html .= '<li><a href="' . esc_url( $url ) . '" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">' . $desenho . '</svg>' . $nome . '</a></li>';
		}
	}
	return $html ? '<ul class="ocap-redes">' . $html . '</ul>' : '';
}

function ocapitao_ver_rodape(): void {
	$revista = ocapitao_ligacoes()['revista'];
	?>
	<footer class="ocap-rodape"><div class="ocap-rodape__linha">
		<a class="ocap-rodape__marca" href="/"><img src="<?php echo esc_url( OCAPITAO_URL . 'assets/selo.svg' ); ?>" width="72" height="72" alt="">O Capitão Barbershop</a>
		<?php echo ocapitao_redes(); // phpcs:ignore -- já escapado ?>
		<ul>
			<li><a href="/marcar/">Marcar hora</a></li>
			<li><a href="/#precos">Preços</a></li>
			<li><a href="/#contactos">Onde estamos</a></li>
			<?php if ( $revista ) : ?><li><a href="<?php echo esc_url( $revista ); ?>" target="_blank" rel="noopener">Revista</a></li><?php endif; ?>
			<li><a href="/area/" rel="nofollow">Entrada da equipa</a></li>
		</ul>
	</div></footer>
	<?php
}
