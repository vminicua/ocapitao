<?php
/** php wordpress/testes/testar.php (precisa das extensões sqlite3 e mbstring). */
error_reporting( E_ALL );
ob_start();
set_error_handler( function ( $n, $m, $f, $l ) { throw new ErrorException( $m, 0, $n, $f, $l ); } );
require __DIR__ . '/wordpress_falso.php';
require dirname( __DIR__ ) . '/ocapitao-marcacoes/ocapitao-marcacoes.php';
ocapitao_instalar();

$falhas = 0;
$feitos = 0;
function igual( $esperado, $obtido, string $que ): void {
	global $falhas, $feitos;
	$feitos++;
	if ( $esperado !== $obtido ) {
		$falhas++;
		fwrite( STDERR, "FALHOU: $que\n  esperado: " . var_export( $esperado, true ) . "\n  obtido:   " . var_export( $obtido, true ) . "\n" );
	}
}
function estado( $resposta ) { return is_wp_error( $resposta ) ? $resposta->dados['status'] : 200; }
function segredo( string $valor ): string {
	// O mesmo formato do Django, com poucas voltas para o teste ser rápido.
	return 'pbkdf2_sha256$2000$salteste$' . base64_encode( hash_pbkdf2( 'sha256', $valor, 'salteste', 2000, 32, true ) );
}

$_SERVER['REMOTE_ADDR'] = '10.0.0.1';
const ANA = 'aaaaaaaa-0000-4000-8000-000000000001', BETO = 'aaaaaaaa-0000-4000-8000-000000000002';
const CORTE = 'bbbbbbbb-0000-4000-8000-000000000001', TRANCAS = 'bbbbbbbb-0000-4000-8000-000000000002';
$fuso  = new DateTimeZone( 'Africa/Maputo' );
$dia   = ( new DateTimeImmutable( '+3 days', $fuso ) )->format( 'Y-m-d' );
$as    = fn( string $hora, ?string $d = null ) => ( new DateTimeImmutable( ( $d ?? $dia ) . " $hora", $fuso ) )->getTimestamp();
$agenda = array(
	'negocio'   => array( 'nome' => 'O Capitão', 'morada' => 'Rua de Teste', 'cidade' => 'Maputo', 'telefone' => '841234567', 'email' => '', 'moeda' => 'MT', 'fuso' => 'Africa/Maputo', 'abre' => '08:00', 'fecha' => '12:00', 'dias_fechados' => array(), 'passo' => 30 ),
	'servicos'  => array(
		array( 'id' => CORTE, 'categoria' => 'Cortes', 'nome' => 'Corte normal', 'minutos' => 30, 'preco' => '150.00', 'descricao' => '' ),
		array( 'id' => TRANCAS, 'categoria' => 'Tranças', 'nome' => 'Trançar', 'minutos' => 120, 'preco' => '200.00', 'descricao' => '<b>x</b>' ),
	),
	'barbeiros' => array( array( 'id' => ANA, 'nome' => 'Ana' ), array( 'id' => BETO, 'nome' => 'Beto' ) ),
	'ocupado'   => array( array( 'barbeiro' => ANA, 'inicio' => $as( '09:00' ), 'fim' => $as( '10:00' ) ) ),
	'marcacoes' => array(
		array( 'id' => 'm1', 'barbeiro' => ANA, 'inicio' => $as( '09:00' ), 'fim' => $as( '10:00' ), 'cliente' => 'Cliente da Ana', 'servico' => 'Corte', 'estado' => 'confirmed' ),
		array( 'id' => 'm2', 'barbeiro' => BETO, 'inicio' => $as( '11:00' ), 'fim' => $as( '11:30' ), 'cliente' => 'Cliente do Beto', 'servico' => 'Corte', 'estado' => 'scheduled' ),
	),
	'contas'    => array(
		array( 'id' => 1, 'nome' => 'Chefe', 'entradas' => array( 'chefe' ), 'papel' => 'admin', 'colaborador' => '', 'segredo' => segredo( 'uma frase comprida' ) ),
		array( 'id' => 2, 'nome' => 'Ana', 'entradas' => array( 'ana', 'ana@teste.local' ), 'papel' => 'barbeiro', 'colaborador' => ANA, 'segredo' => segredo( '8274' ) ),
	),
	'resultados' => array(),
);

/* Horários */
$n = $agenda['negocio'];
igual( 8, count( ocapitao_horas_livres( $n, $dia, 30, array( ANA ), array(), 0 ) ), 'oito horas de 30 min entre as 8h e as 12h' );
igual( $as( '10:00' ), array_key_last( ocapitao_horas_livres( $n, $dia, 120, array( ANA ), array(), 0 ) ), 'um serviço de 2 h tem de acabar antes do fecho' );
$quinta = '2026-12-17';
igual( null, ocapitao_janela( array( 'dias_fechados' => array( 3 ) ) + $n, $quinta ), '3 é quinta-feira, como na aplicação' );
igual( 4 * 3600 + 1800, ( fn( $j ) => $j[1] - $j[0] )( ocapitao_janela( array( 'abre' => '20:00', 'fecha' => '00:30' ) + $n, $quinta ) ), 'fecho depois da meia-noite' );
igual( null, ocapitao_janela( $n, '2026-02-30' ), 'dia que não existe' );
igual( BETO, ocapitao_menos_ocupado( array( ANA, BETO ), array( array( ANA, 0, 10 ) ), 0, 100 ), 'escolhe quem tem menos trabalho' );

/* Telefones */
foreach ( array( '84 123 4567' => '+258841234567', '+258 84-123-4567' => '+258841234567', '00258841234567' => '+258841234567', '+27821234567' => '+27821234567', '1234' => null, '811234567' => null, 'abc' => null, '+25884123' => null ) as $texto => $certo ) {
	igual( $certo, ocapitao_telefone( (string) $texto ), "telefone $texto" );
}

/* Chave da loja */
$chave = str_repeat( 'k', 64 );
$loja  = new WP_REST_Request( array(), array( 'x-capitao-chave' => $chave ) );
igual( 401, estado( ocapitao_e_a_loja( $loja ) ), 'sem código guardado ninguém é a loja' );
update_option( 'ocapitao_chave', hash( 'sha256', $chave ) );
igual( true, ocapitao_e_a_loja( $loja ), 'chave certa' );
igual( 401, estado( ocapitao_e_a_loja( new WP_REST_Request( array(), array( 'x-capitao-chave' => hash( 'sha256', $chave ) ) ) ) ), 'o código mostrado não serve de chave' );
$GLOBALS['ssl'] = false;
igual( 401, estado( ocapitao_e_a_loja( $loja ) ), 'sem HTTPS recusa' );
$GLOBALS['ssl'] = true;
igual( 403, estado( ocapitao_mesma_casa( new WP_REST_Request( array(), array( 'x-capitao' => '1', 'origin' => 'https://outro.test' ) ) ) ), 'outra origem' );
igual( 403, estado( ocapitao_mesma_casa( new WP_REST_Request( array(), array( 'origin' => 'https://site.test' ) ) ) ), 'sem cabeçalho próprio' );
igual( true, ocapitao_mesma_casa( new WP_REST_Request( array(), array( 'x-capitao' => '1', 'origin' => 'https://site.test' ) ) ), 'pedido da própria página' );

/* Antes de a loja ligar */
igual( false, ocapitao_api_catalogo()['aberto'], 'sem loja não há marcações' );
igual( 39, count( ocapitao_servicos() ), 'mas os preços aparecem' );
igual( 400, estado( ocapitao_api_receber_agenda( new WP_REST_Request( array( 'negocio' => array() ) ) ) ), 'agenda incompleta' );
igual( array( 'ok' => true ), ocapitao_api_receber_agenda( new WP_REST_Request( $agenda ) ), 'recebe a agenda' );
igual( 'x', ocapitao_servicos()[1]['descricao'], 'sem HTML nos textos' );
igual( false, str_contains( json_encode( $wpdb->get_results( 'SELECT * FROM wp_ocapitao_contas' ) ), explode( '$', segredo( '8274' ) )[3] ), 'o resumo do Django não fica na base' );

/* Marcar */
$bilhete = ocapitao_bilhete( time() - 60 );
$pedir   = fn( array $muda = array() ) => ocapitao_api_marcar( new WP_REST_Request( $muda + array( 'servico' => CORTE, 'barbeiro' => ANA, 'inicio' => (string) $as( '08:00' ), 'nome' => 'Carlos', 'telefone' => '841111111', 'bilhete' => $bilhete, 'apelido2' => '' ) ) );
igual( 400, estado( $pedir( array( 'apelido2' => 'robô' ) ) ), 'armadilha para robôs' );
igual( 400, estado( $pedir( array( 'bilhete' => ocapitao_bilhete() ) ) ), 'formulário enviado depressa demais' );
igual( 400, estado( $pedir( array( 'bilhete' => ( time() - 60 ) . '.falso' ) ) ), 'bilhete falso' );
igual( 400, estado( $pedir( array( 'telefone' => '12' ) ) ), 'telefone errado' );
igual( 400, estado( $pedir( array( 'nome' => 'http://spam.test' ) ) ), 'nome com endereço' );
igual( 400, estado( $pedir( array( 'servico' => 'outro' ) ) ), 'serviço que não existe' );
$livre = ocapitao_horas_do_pedido( '', ANA, ocapitao_dia( $as( '08:00' ) ) );
igual( array( '', 30, true ), array( $livre['servico']['nome'], $livre['servico']['minutos'], isset( $livre['livres'][ $as( '08:00' ) ] ) ), 'sem serviço escolhido reserva meia hora' );
igual( 409, estado( $pedir( array( 'inicio' => (string) $as( '09:30' ) ) ) ), 'hora ocupada na loja' );
igual( 409, estado( $pedir( array( 'inicio' => (string) ( $as( '08:00' ) + 60 ) ) ) ), 'hora fora da grelha' );
igual( 409, estado( $pedir( array( 'inicio' => (string) $as( '12:00' ) ) ) ), 'depois do fecho' );
igual( 400, estado( $pedir( array( 'inicio' => (string) ( time() + 90 * 86400 ) ) ) ), 'longe demais' );
igual( '08:00', $pedir()['hora'], 'marcação aceite' );
igual( '08:00', $pedir()['hora'], 'repetir o mesmo pedido não duplica' );
igual( '1', $wpdb->get_var( 'SELECT COUNT(*) FROM wp_ocapitao_marcacoes' ), 'uma só linha' );
igual( 409, estado( $pedir( array( 'telefone' => '842222222' ) ) ), 'segunda pessoa na mesma hora' );
igual( 'Beto', $pedir( array( 'telefone' => '842222222', 'barbeiro' => '' ) )['barbeiro'], 'qualquer um: fica com o que está livre' );
igual( 200, estado( $pedir( array( 'inicio' => (string) $as( '10:00' ) ) ) ), 'segunda do mesmo telefone' );
igual( 200, estado( $pedir( array( 'inicio' => (string) $as( '10:30' ) ) ) ), 'terceira do mesmo telefone' );
igual( 429, estado( $pedir( array( 'inicio' => (string) $as( '11:00' ) ) ) ), 'limite por telefone' );

/* Entrega à loja */
$pendentes = ocapitao_api_pendentes()['marcacoes'];
igual( 4, count( $pendentes ), 'quatro por entregar' );
igual( '+258841111111', $pendentes[0]['telefone'], 'a loja recebe o telefone' );
$resultados = array( array( 'id' => $pendentes[0]['id'], 'estado' => 'recebida' ), array( 'id' => $pendentes[1]['id'], 'estado' => 'recusada', 'motivo' => 'Já não existe.' ) );
ocapitao_api_receber_agenda( new WP_REST_Request( array( 'resultados' => $resultados ) + $agenda ) );
igual( 2, count( ocapitao_api_pendentes()['marcacoes'] ), 'só ficam as que faltam' );
igual( '', $wpdb->get_var( "SELECT telefone || nome FROM wp_ocapitao_marcacoes WHERE estado = 'recebida'" ), 'os dados do cliente entregue são apagados' );
igual( '+258842222222', $wpdb->get_var( "SELECT telefone FROM wp_ocapitao_marcacoes WHERE estado = 'recusada'" ), 'os da recusada ficam, para se poder ligar' );

/* Entrada */
$sessao = function ( string $nome, string $segredo ) use ( $wpdb ) {
	$conta = ocapitao_entrar( $nome, $segredo );
	if ( is_wp_error( $conta ) ) {
		return $conta;
	}
	// O cookie não chega a lado nenhum na linha de comandos: põe-se uma ficha conhecida na sessão nova.
	$ficha = bin2hex( random_bytes( 32 ) );
	$wpdb->query( "UPDATE wp_ocapitao_sessoes SET marca = '" . hash( 'sha256', $ficha ) . "' WHERE rowid = (SELECT MAX(rowid) FROM wp_ocapitao_sessoes)" );
	$_COOKIE[ OCAPITAO_COOKIE ] = $ficha;
	return $conta;
};
$datas  = array( 'de' => $dia, 'ate' => $dia );
$ver    = fn( string $f, array $mais = array() ) => $f( new WP_REST_Request( $mais + $datas ) );
ocapitao_api_receber_vendas( new WP_REST_Request( array( 'vendas' => array(
	array( 'id' => 'v1', 'em' => $as( '09:00' ), 'area' => 'barbershop', 'estado' => 'completed', 'descricao' => 'Corte', 'vendedor' => 'Ana', 'recibo' => '1', 'total' => '150.00', 'desconto' => '0', 'divida' => '0', 'pagamentos' => array( 'cash' => '100.10', 'mpesa' => '49.90' ) ),
	array( 'id' => 'v2', 'em' => $as( '23:59' ), 'area' => 'bar', 'estado' => 'completed', 'descricao' => 'Cerveja', 'vendedor' => '', 'recibo' => '2', 'total' => '70', 'desconto' => '10', 'divida' => '20', 'pagamentos' => array( 'cash' => '50' ) ),
	array( 'id' => 'v3', 'em' => $as( '10:00' ), 'area' => 'bar', 'estado' => 'cancelled', 'descricao' => 'X', 'vendedor' => '', 'recibo' => '3', 'total' => '999', 'desconto' => '0', 'divida' => '0', 'pagamentos' => array() ),
	array( 'id' => 'v4', 'em' => $as( '23:59' ) + 60, 'area' => 'bar', 'estado' => 'completed', 'descricao' => 'Dia seguinte', 'vendedor' => '', 'recibo' => '4', 'total' => '5', 'desconto' => '0', 'divida' => '0', 'pagamentos' => array() ),
) ) ) );
igual( 401, estado( $ver( 'ocapitao_api_contas' ) ), 'contas sem sessão' );
igual( 401, estado( $ver( 'ocapitao_api_agenda' ) ), 'agenda sem sessão' );
igual( 401, estado( $sessao( 'ana', '0000' ) ), 'PIN errado' );
igual( 'Ana', $sessao( ' ANA ', '8274' )->nome, 'entra com o PIN da aplicação' );
$minhas = $ver( 'ocapitao_api_agenda', array( 'barbeiro' => BETO, 'colaborador' => BETO ) )['marcacoes'];
igual( array( 'Carlos', 'Cliente da Ana', 'Carlos' ), array_column( array( $minhas[1], $minhas[0], $minhas[2] ), 'cliente' ), 'vê as suas e as novas do site, nunca as do Beto' );
igual( 403, estado( $ver( 'ocapitao_api_contas' ) ), 'o barbeiro não vê as contas' );
igual( 'Chefe', $sessao( 'chefe', 'uma frase comprida' )->nome, 'administrador com a password do site' );
$contas = $ver( 'ocapitao_api_contas' );
igual( array( 220.0, 2, 20.0, 10.0, 1 ), array( (float) $contas['resumo']['total'], (int) $contas['resumo']['vendas'], (float) $contas['resumo']['divida'], (float) $contas['resumo']['desconto'], $contas['resumo']['canceladas'] ), 'resumo do dia, sem canceladas nem o dia seguinte' );
igual( array( array( 'metodo' => 'cash', 'total' => 150.1 ), array( 'metodo' => 'mpesa', 'total' => 49.9 ) ), $contas['metodos'], 'por forma de pagamento' );
igual( 3, count( $contas['vendas'] ), 'lista inclui a cancelada' );
igual( 400, estado( $ver( 'ocapitao_api_contas', array( 'de' => '2027-01-02', 'ate' => '2027-01-01' ) ) ), 'datas trocadas' );
igual( 403, estado( $ver( 'ocapitao_api_agenda' ) ), 'administrador sem agenda própria' );
$wpdb->query( 'UPDATE wp_ocapitao_sessoes SET vista = vista - 901' );
igual( 401, estado( $ver( 'ocapitao_api_contas' ) ), 'sessão parada termina' );

/* Mudança de PIN e saída de um colaborador */
$sessao( 'ana', '8274' );
$mudou = $agenda;
$mudou['contas'][1]['segredo'] = segredo( '9385' );
ocapitao_api_receber_agenda( new WP_REST_Request( $mudou ) );
igual( 401, estado( $ver( 'ocapitao_api_agenda' ) ), 'PIN mudado na aplicação fecha a sessão' );
igual( 'Ana', $sessao( 'ana', '9385' )->nome, 'entra com o PIN novo' );
unset( $mudou['contas'][1] );
ocapitao_api_receber_agenda( new WP_REST_Request( $mudou ) );
igual( 401, estado( $ver( 'ocapitao_api_agenda' ) ), 'conta retirada perde logo o acesso' );

/* Bloqueio */
ocapitao_api_receber_agenda( new WP_REST_Request( $agenda ) );
for ( $i = 0; $i < 5; $i++ ) {
	igual( 401, estado( ocapitao_entrar( 0 === $i % 2 ? 'ana' : 'ana@teste.local', "000$i" ) ), 'tentativa errada' );
}
igual( 429, estado( ocapitao_entrar( 'ana', '8274' ) ), 'bloqueada, mesmo com o PIN certo' );
igual( array( 0, 900, 1800, 86400 ), array( ocapitao_bloqueio( 4 ), ocapitao_bloqueio( 5 ), ocapitao_bloqueio( 6 ), ocapitao_bloqueio( 60 ) ), 'bloqueio a dobrar, até um dia' );
for ( $i = 0; $i < 40; $i++ ) {
	$ultima = ocapitao_entrar( "desconhecido$i", 'x' );
	if ( 429 === estado( $ultima ) ) {
		break;
	}
}
igual( 429, estado( $ultima ), 'demasiadas tentativas do mesmo sítio' );

/* Peças do site */
igual( array( 'Todos os dias, das 8h às 12h' ), ocapitao_horario(), 'horário' );
$GLOBALS['opcoes']['ocapitao_loja']['negocio']['dias_fechados'] = array( 6, 0 );
$GLOBALS['opcoes']['ocapitao_loja']['negocio']['fecha'] = '20:30';
igual( array( 'Aberto das 8h às 20h30', 'Fechado: segunda e domingo' ), ocapitao_horario(), 'horário com dias fechados' );
igual( true, str_contains( ocapitao_peca( 'contactos' ), '6HGR+8GQ Chinguize' ), 'localização' );
igual( false, str_contains( ocapitao_peca( 'rodape' ), 'Instagram' ), 'rede por preencher não aparece' );
$GLOBALS['opcoes']['ocapitao_ligacoes'] = array( 'instagram' => 'https://www.instagram.com/teste', 'revista' => 'https://exemplo.test/revista.pdf' );
igual( true, str_contains( ocapitao_peca( 'rodape' ), 'instagram.com/teste' ), 'rede preenchida aparece' );
igual( true, str_contains( ocapitao_peca( 'revista' ), 'revista.pdf' ), 'revista' );
igual( true, count( ocapitao_proximas_horas( 6 )['horas'] ) > 0 && str_contains( ocapitao_peca( 'livres' ), '/marcar/?dia=' ), 'próximas horas livres' );
igual( '1 000 MT', ocapitao_preco( 1000.0 ), 'preço' );
igual( true, str_contains( ocapitao_peca( 'contactos' ), 'https://wa.me/258841234567' ), 'WhatsApp' );
igual( true, str_contains( ocapitao_peca( 'precario' ), '/marcar/?servico=' . CORTE ), 'o preço leva à marcação' );
$GLOBALS['opcoes']['ocapitao_loja']['recebido_em'] = time() - 4 * 86400;
igual( false, ocapitao_api_catalogo()['aberto'], 'loja sem dar sinal há quatro dias' );

ocapitao_apagar_dados();
igual( array(), ocapitao_loja(), 'loja esquecida' );
igual( 401, estado( ocapitao_entrar( 'ana', '8274' ) ), 'depois de desligar a loja, o PIN certo já não entra' );

ob_end_clean();
echo $falhas ? "$falhas de $feitos falharam.\n" : "$feitos verificações passaram.\n";
exit( $falhas ? 1 : 0 );
