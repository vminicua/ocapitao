import Swal from 'sweetalert2'

import { showCloudConnectDialog, showInfoAlert } from '../../lib/alerts'
import type { SyncState } from '../../types/models'
import { AppIcon } from './AppIcon'

interface CloudStatusProps {
  compact?: boolean
  syncState: SyncState
  onConnect?: (password: string) => Promise<{ ok: boolean; message: string }>
}

export function CloudStatus({ compact = false, syncState, onConnect }: CloudStatusProps) {
  const databaseOnline = syncState.database_online ?? syncState.postgres_online ?? false
  const toneClass = compact
    ? syncState.online
      ? 'is-success'
      : 'is-danger'
    : syncState.online
      ? 'is-success'
      : syncState.api_online
        ? 'is-warning'
        : 'is-danger'
  const shortLabel = syncState.online
    ? 'Cloud ligada'
    : syncState.api_online
      ? 'Cloud parcial'
      : 'API local off'

  const attention = syncState.attention_count ?? 0
  const waiting = syncState.pending_count + attention
  const waitingLabel = waiting
    ? `${waiting} ${waiting === 1 ? 'alteração' : 'alterações'} por enviar para a cloud`
    : 'Tudo sincronizado com a cloud'

  async function handleClick() {
    if (databaseOnline) {
      void Swal.fire({
        icon: waiting ? 'info' : 'success',
        title: 'Estado da cloud',
        html: `
          <p><strong>${waitingLabel}</strong></p>
          ${waiting ? '<p>São enviadas sozinhas. Pode continuar a trabalhar.</p>' : ''}
          ${attention ? `<p>${attention} precisam de atenção em Configurações.</p>` : ''}
        `,
        confirmButtonText: 'OK',
        confirmButtonColor: '#17458c',
      })
    } else if (onConnect) {
      await showCloudConnectDialog(onConnect)
    } else {
      void showInfoAlert(
        'Estado da cloud',
        `
          <p><strong>${syncState.label ?? shortLabel}</strong></p>
          <p>API local: ${syncState.api_online ? 'ligada' : 'desligada'}</p>
          <p>MySQL: desligado</p>
          <p>Pendências: ${syncState.pending_count}</p>
          ${syncState.last_error ? `<p style="margin-top:12px;color:#a2533b;">${syncState.last_error}</p>` : ''}
        `,
      )
    }
  }

  return (
    <button
      type="button"
      className={`cloud-status ${compact ? 'cloud-status--compact' : ''} ${toneClass}`}
      title={syncState.online || waiting ? waitingLabel : syncState.last_error || syncState.label}
      aria-label={`${shortLabel}. ${syncState.online || waiting ? waitingLabel : ''}`}
      onClick={() => void handleClick()}
    >
      <div className="cloud-status__icon">
        <AppIcon name="cloud" className="app-icon" />
      </div>
      {waiting > 0 ? (
        <span className="cloud-status__badge">{waiting > 99 ? '99+' : waiting}</span>
      ) : syncState.online ? (
        <span className="cloud-status__badge is-done">
          <AppIcon name="check" />
        </span>
      ) : null}
      {compact ? null : (
        <div className="cloud-status__copy">
          <strong>{shortLabel}</strong>
          <span>{syncState.online ? 'Sincronização pronta' : databaseOnline ? 'Ver detalhes' : 'Clique para ligar'}</span>
        </div>
      )}
    </button>
  )
}
