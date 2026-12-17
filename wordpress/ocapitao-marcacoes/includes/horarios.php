<?php
/**
 * Contas de horários. Sem WordPress, para poderem ser testadas sozinhas.
 * Seguem as mesmas regras de backend/barbershop/scheduling.py.
 */

/** Abertura e fecho de um dia (AAAA-MM-DD) em segundos, ou null se a casa fecha. */
function ocapitao_janela( array $negocio, string $dia ): ?array {
	$fuso  = new DateTimeZone( $negocio['fuso'] ?? 'Africa/Maputo' );
	$data  = DateTimeImmutable::createFromFormat( '!Y-m-d', $dia, $fuso );
	if ( ! $data || $data->format( 'Y-m-d' ) !== $dia ) {
		return null;
	}
	// 0 = segunda, como na aplicação.
	if ( in_array( (int) $data->format( 'N' ) - 1, array_map( 'intval', $negocio['dias_fechados'] ?? array() ), true ) ) {
		return null;
	}
	$abre  = $data->modify( $negocio['abre'] ?? '08:00' );
	$fecha = $data->modify( $negocio['fecha'] ?? '22:00' );
	if ( $fecha <= $abre ) {
		$fecha = $fecha->modify( '+1 day' );
	}
	return array( $abre->getTimestamp(), $fecha->getTimestamp() );
}

/**
 * Horas livres de um dia.
 *
 * @param array $barbeiros Ids dos barbeiros a considerar.
 * @param array $ocupado   Lista de [ barbeiro, inicio, fim ].
 * @return array<int, string[]> Hora de início => barbeiros livres.
 */
function ocapitao_horas_livres( array $negocio, string $dia, int $minutos, array $barbeiros, array $ocupado, int $desde ): array {
	$janela = ocapitao_janela( $negocio, $dia );
	if ( ! $janela || $minutos <= 0 || ! $barbeiros ) {
		return array();
	}
	[ $abre, $fecha ] = $janela;
	$passo   = max( 5, (int) ( $negocio['passo'] ?? 30 ) ) * 60;
	$duracao = $minutos * 60;
	$livres  = array();
	for ( $inicio = $abre; $inicio + $duracao <= $fecha; $inicio += $passo ) {
		if ( $inicio < $desde ) {
			continue;
		}
		$quem = array();
		foreach ( $barbeiros as $barbeiro ) {
			foreach ( $ocupado as [ $dono, $de, $ate ] ) {
				if ( $dono === $barbeiro && $de < $inicio + $duracao && $ate > $inicio ) {
					continue 2;
				}
			}
			$quem[] = $barbeiro;
		}
		if ( $quem ) {
			$livres[ $inicio ] = $quem;
		}
	}
	return $livres;
}

/** Entre vários barbeiros livres, o que tem menos tempo ocupado nesse dia. */
function ocapitao_menos_ocupado( array $barbeiros, array $ocupado, int $de, int $ate ): string {
	$tempo = array_fill_keys( $barbeiros, 0 );
	foreach ( $ocupado as [ $dono, $inicio, $fim ] ) {
		if ( isset( $tempo[ $dono ] ) ) {
			$tempo[ $dono ] += max( 0, min( $fim, $ate ) - max( $inicio, $de ) );
		}
	}
	asort( $tempo );
	return (string) array_key_first( $tempo );
}

/** Número em formato internacional, ou null se não parecer um telefone. */
function ocapitao_telefone( string $texto ): ?string {
	$texto   = trim( $texto );
	$digitos = preg_replace( '/\D/', '', $texto );
	if ( str_starts_with( $digitos, '00' ) ) {
		$digitos = substr( $digitos, 2 );
		$texto   = '+' . $digitos;
	}
	if ( preg_match( '/^(258)?(8[2-7]\d{7})$/', $digitos, $partes ) ) {
		return '+258' . $partes[2];
	}
	// Clientes de fora têm de escrever o indicativo.
	if ( str_starts_with( $texto, '+' ) && ! str_starts_with( $digitos, '258' ) && preg_match( '/^[1-9]\d{8,14}$/', $digitos ) ) {
		return '+' . $digitos;
	}
	return null;
}

/** Segundos de bloqueio depois de N falhas seguidas: 15 min à quinta, depois o dobro, até 24 h. */
function ocapitao_bloqueio( int $falhas ): int {
	return $falhas < 5 ? 0 : (int) min( 86400, 900 * 2 ** min( 10, $falhas - 5 ) );
}

/** Separa o segredo cifrado que o Django guarda. */
function ocapitao_ler_segredo( string $segredo ): ?array {
	$partes = explode( '$', $segredo );
	if ( 4 !== count( $partes ) || 'pbkdf2_sha256' !== $partes[0] ) {
		return null;
	}
	$voltas = (int) $partes[1];
	if ( $voltas < 1000 || $voltas > 5000000 || '' === $partes[2] || 32 !== strlen( (string) base64_decode( $partes[3], true ) ) ) {
		return null;
	}
	return array( 'voltas' => $voltas, 'sal' => $partes[2], 'resumo' => $partes[3] );
}

/**
 * Prova guardada na base de dados. A pimenta está no wp-config.php: quem copiar
 * só a base de dados não consegue adivinhar os PIN, apesar de serem curtos.
 */
function ocapitao_prova( string $resumo, string $pimenta ): string {
	return hash_hmac( 'sha256', $resumo, $pimenta );
}

function ocapitao_confere( string $tentativa, string $sal, int $voltas, string $prova, string $pimenta ): bool {
	$resumo = base64_encode( hash_pbkdf2( 'sha256', $tentativa, $sal, $voltas, 32, true ) );
	return hash_equals( $prova, ocapitao_prova( $resumo, $pimenta ) );
}
