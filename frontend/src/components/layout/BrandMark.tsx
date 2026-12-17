interface BrandMarkProps {
  compact?: boolean
  iconOnly?: boolean
}

export function BrandMark({ compact = false, iconOnly = false }: BrandMarkProps) {
  return (
    <div className={`brand-mark ${compact ? 'is-compact' : ''} ${iconOnly ? 'is-icon-only' : ''}`}>
      <img src="/branding/ocapitao-selo.svg" alt={iconOnly ? 'O Capitão' : ''} className="brand-mark__logo" draggable="false" />
      <div className="brand-mark__copy">
        <strong>O Capitão</strong>
      </div>
    </div>
  )
}
