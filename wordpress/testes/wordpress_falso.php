<?php
/** O mínimo de WordPress para correr o plugin nos testes, com SQLite em memória. */
define( 'ABSPATH', sys_get_temp_dir() . '/ocapitao-testes/' );
define( 'DB_NAME', 'teste' );
define( 'DAY_IN_SECONDS', 86400 );
define( 'HOUR_IN_SECONDS', 3600 );
define( 'OBJECT_K', 'OBJECT_K' );
define( 'ARRAY_A', 'ARRAY_A' );
if ( ! is_dir( ABSPATH . 'wp-admin/includes' ) ) {
	mkdir( ABSPATH . 'wp-admin/includes', 0777, true );
}
file_put_contents( ABSPATH . 'wp-admin/includes/upgrade.php', '<?php' );

$GLOBALS['opcoes'] = array();
$GLOBALS['rotas']  = array();
function add_action() {}
function add_filter() {}
function add_shortcode() {}
function __return_true() { return true; }
function plugin_dir_path( $f ) { return dirname( $f ) . '/'; }
function plugin_dir_url() { return '/'; }
function register_activation_hook() {}
function get_option( $n, $d = false ) { return $GLOBALS['opcoes'][ $n ] ?? $d; }
function delete_option( $n ) { unset( $GLOBALS['opcoes'][ $n ] ); return true; }
function update_option( $n, $v ) { $GLOBALS['opcoes'][ $n ] = $v; return true; }
function wp_cache_delete() {}
function home_url() { return 'https://site.test'; }
function is_ssl() { return $GLOBALS['ssl'] ?? true; }
function wp_parse_url( $u, $c = -1 ) { return parse_url( $u, $c ); }
function wp_salt( $n ) { return 'sal-de-teste-' . $n; }
function wp_json_encode( $v ) { return json_encode( $v ); }
function sanitize_text_field( $t ) { return trim( preg_replace( '/\s+/', ' ', strip_tags( $t ) ) ); }
function sanitize_email( $t ) { return filter_var( $t, FILTER_VALIDATE_EMAIL ) ?: ''; }
function esc_html( $t ) { return htmlspecialchars( (string) $t, ENT_QUOTES ); }
function esc_attr( $t ) { return esc_html( $t ); }
function esc_url( $t ) { return esc_html( $t ); }
function current_user_can() { return false; }
function is_wp_error( $v ) { return $v instanceof WP_Error; }
function wp_generate_uuid4() { return vsprintf( '%s%s-%s-%s-%s-%s%s%s', str_split( bin2hex( random_bytes( 16 ) ), 4 ) ); }
function dbDelta( $sql ) { $GLOBALS['wpdb']->criar( $sql ); }

class WP_Error {
	public function __construct( public $codigo, public $mensagem, public $dados ) {}
}
class WP_REST_Request implements ArrayAccess {
	public function __construct( private array $campos = array(), private array $cabecalhos = array() ) {}
	public function get_header( $n ) { return $this->cabecalhos[ $n ] ?? null; }
	public function get_json_params() { return $this->campos; }
	public function offsetExists( mixed $o ): bool { return isset( $this->campos[ $o ] ); }
	public function offsetGet( mixed $o ): mixed { return $this->campos[ $o ] ?? null; }
	public function offsetSet( mixed $o, mixed $v ): void {}
	public function offsetUnset( mixed $o ): void {}
}
class Base_Falsa {
	public $prefix = 'wp_', $last_error = '';
	private SQLite3 $db;
	public function __construct() {
		$this->db = new SQLite3( ':memory:' );
		$this->db->enableExceptions( true );
	}
	public function get_charset_collate() { return ''; }
	public function criar( $sql ) {
		$sql = preg_replace( array( '/,\s*KEY \w+ \([^)]*\)/', '/ENGINE=.*$/', '/ unsigned/' ), '', $sql );
		$this->db->exec( $sql );
	}
	public function prepare( $sql, ...$valores ) {
		return preg_replace_callback( '/%[sd]/', function ( $m ) use ( &$valores ) {
			$v = array_shift( $valores );
			return '%d' === $m[0] ? (string) (int) $v : "'" . SQLite3::escapeString( (string) $v ) . "'";
		}, $sql );
	}
	private function traduzir( $sql ) {
		$sql = str_replace( 'START TRANSACTION', 'BEGIN', $sql );
		$sql = preg_replace( '/SELECT (GET|RELEASE)_LOCK\(.*\)/', 'SELECT 1', $sql );
		$sql = str_replace( array( 'ON DUPLICATE KEY UPDATE', 'VALUES(ultima)', 'IF(' ), array( 'ON CONFLICT(chave) DO UPDATE SET', 'excluded.ultima', 'IIF(' ), $sql );
		return $sql;
	}
	public function query( $sql ) { $this->db->exec( $this->traduzir( $sql ) ); return $this->db->changes(); }
	public function get_results( $sql, $modo = '' ) {
		$r = $this->db->query( $this->traduzir( $sql ) );
		$linhas = array();
		while ( $l = $r->fetchArray( SQLITE3_ASSOC ) ) {
			$l = array_map( fn( $v ) => null === $v ? null : (string) $v, $l );
			if ( OBJECT_K === $modo ) { $linhas[ reset( $l ) ] = (object) $l; } else { $linhas[] = ARRAY_A === $modo ? $l : (object) $l; }
		}
		return $linhas;
	}
	public function get_row( $sql, $modo = '' ) { return $this->get_results( $sql, $modo )[0] ?? null; }
	public function get_col( $sql ) { return array_map( fn( $l ) => reset( $l ), $this->get_results( $sql, ARRAY_A ) ); }
	public function get_var( $sql ) { return $this->get_col( $sql )[0] ?? null; }
	private function gravar( $verbo, $t, $d ) {
		return $this->query( "$verbo INTO $t (" . implode( ',', array_keys( $d ) ) . ') VALUES (' . implode( ',', array_map( fn( $v ) => $this->prepare( '%s', $v ), $d ) ) . ')' );
	}
	public function insert( $t, $d ) { return $this->gravar( 'INSERT', $t, $d ); }
	public function replace( $t, $d ) { return $this->gravar( 'REPLACE', $t, $d ); }
	private function pares( $d, $s ) { return implode( $s, array_map( fn( $k, $v ) => $k . '=' . $this->prepare( '%s', $v ), array_keys( $d ), $d ) ); }
	public function update( $t, $d, $onde ) { return $this->query( "UPDATE $t SET " . $this->pares( $d, ',' ) . ' WHERE ' . $this->pares( $onde, ' AND ' ) ); }
	public function delete( $t, $onde ) { return $this->query( "DELETE FROM $t WHERE " . $this->pares( $onde, ' AND ' ) ); }
}
$GLOBALS['wpdb'] = new Base_Falsa();
