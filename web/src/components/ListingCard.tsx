import { useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Footprints,
  Heart,
  MapPin,
  RotateCcw,
  Sparkles,
  Trash2,
} from 'lucide-react';
import type { Listing } from '../types';

interface Props {
  item: Listing;
  isFavorite: boolean;
  isDiscarded: boolean;
  onToggleFavorite: (id: string) => void;
  onToggleDiscard: (id: string) => void;
  onBeforeOpenExternal: (id: string) => void;
}

function formatARS(val: number | null): string {
  if (val === null || Number.isNaN(val)) return 'Sin informar';
  return '$' + val.toLocaleString('es-AR');
}

export function ListingCard({
  item,
  isFavorite,
  isDiscarded,
  onToggleFavorite,
  onToggleDiscard,
  onBeforeOpenExternal,
}: Props) {
  const [imgFailed, setImgFailed] = useState(false);
  const [showSecondaryWalk, setShowSecondaryWalk] = useState(false);

  const showPhoto = Boolean(item.cover_image) && !imgFailed;
  const routeKind =
    item.walk_colon?.route_type === 'ruta_peatonal_real' ||
    item.walk_palacio?.route_type === 'ruta_peatonal_real'
      ? 'Recorrido peatonal real'
      : 'Estimación por grilla urbana';

  const shortConfirmedLabels = item.checks
    .filter((c) => c.status === 'cumple')
    .map((c) => c.label);

  return (
    <article
      id={`card-${item.canonical_id}`}
      className={`apt-card ${item.within_10min ? 'is-near' : ''}`}
    >
      {showPhoto && (
        <div className="card-photo-wrap">
          <img
            src={item.cover_image!}
            alt={item.address}
            className="card-photo"
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setImgFailed(true)}
          />
        </div>
      )}

      <div className="card-body">
        <div className="badges-row">
          {item.overall_status === 'cumple' && (
            <span className="pill pill-ok">
              <CheckCircle2 size={13} /> Cumple según aviso
            </span>
          )}
          {item.overall_status === 'posible_candidato' && (
            <span className="pill pill-warn">
              <AlertCircle size={13} /> Faltan datos
            </span>
          )}
          {item.overall_status === 'no_cumple' && (
            <span className="pill pill-err">No cumple</span>
          )}

          {item.within_10min && (
            <span className="pill pill-gold">
              <Footprints size={12} /> ≤ 10 min a pie
            </span>
          )}

          {item.is_new && (
            <span className="pill pill-new">
              <Sparkles size={12} /> Nuevo
            </span>
          )}

          <span className="pill pill-source">{item.primary_source_name}</span>
        </div>

        <h2 className="card-address">{item.address}</h2>
        <p className="card-subline">
          <MapPin size={14} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            {item.zone_display}
            {item.official_barrio &&
            item.official_barrio.toLowerCase() !== item.zone_display.toLowerCase()
              ? ` (barrio oficial: ${item.official_barrio})`
              : ''}{' '}
            · {item.ambientes ?? '?'} amb
            {item.dormitorios !== null ? ` · ${item.dormitorios} dorm` : ''}
            {item.surface_total_m2 ? ` · ${item.surface_total_m2} m²` : ''}
          </span>
        </p>

        <div className="price-grid">
          <div>
            <span className="price-cell-label">Alquiler</span>
            <span className="price-cell-val mono">{formatARS(item.rent_ars)}</span>
          </div>
          <div>
            <span className="price-cell-label">Expensas</span>
            <span className="price-cell-val mono">{formatARS(item.expenses_ars)}</span>
          </div>
          <div>
            <span className="price-cell-label">Total mes</span>
            <span className="price-cell-val total mono">
              {item.total_ars !== null ? formatARS(item.total_ars) : 'A confirmar'}
            </span>
          </div>
        </div>

        {item.price_change && (
          <p className="price-delta">
            Cambio de precio detectado: antes total{' '}
            <span className="mono">{formatARS(item.price_change.previous_total_ars)}</span>
          </p>
        )}

        {item.stale_source_warning && (
          <p className="stale-note">
            Aviso conservado de una revisión previa ({item.primary_source_name} no respondió en la última corrida).
          </p>
        )}

        <div className="walk-box">
          <div className="walk-primary">
            <div className="walk-item">
              <span className="walk-item-title">Teatro Colón</span>
              <span className="walk-item-val mono">
                {item.walk_colon
                  ? `${item.walk_colon.minutes} min · ${item.walk_colon.meters} m`
                  : '—'}
              </span>
            </div>
            <div className="walk-item">
              <span className="walk-item-title">Palacio Libertad</span>
              <span className="walk-item-val mono">
                {item.walk_palacio
                  ? `${item.walk_palacio.minutes} min · ${item.walk_palacio.meters} m`
                  : '—'}
              </span>
            </div>
          </div>

          <div className="walk-route-note">
            <span>{routeKind}</span>
            {item.walk_secondary.length > 0 && (
              <button
                type="button"
                className="text-toggle"
                onClick={() => setShowSecondaryWalk((v) => !v)}
              >
                {showSecondaryWalk ? (
                  <>
                    <span>Ocultar otros destinos</span>
                    <ChevronUp size={14} />
                  </>
                ) : (
                  <>
                    <span>Tren, trabajo y UAI</span>
                    <ChevronDown size={14} />
                  </>
                )}
              </button>
            )}
          </div>

          {showSecondaryWalk && (
            <ul className="walk-secondary-list">
              {item.walk_secondary.map((r) => (
                <li key={r.key}>
                  <span>{r.label}</span>
                  <strong className="mono">
                    {r.minutes} min ({r.meters} m)
                  </strong>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="checks-section">
          {shortConfirmedLabels.length > 0 && (
            <div className="checks-chips">
              {shortConfirmedLabels.map((lbl) => (
                <span key={lbl} className="trait-chip">
                  ✓ {lbl}
                </span>
              ))}
            </div>
          )}

          {item.pending_questions.length > 0 && (
            <div className="pending-box">
              <strong>Qué consultar antes de visitar:</strong>
              <ul>
                {item.pending_questions.map((q) => (
                  <li key={q}>{q}</li>
                ))}
              </ul>
            </div>
          )}

          {item.rejection_reasons.length > 0 && (
            <div className="reject-box">
              <strong>Motivos de descarte automático:</strong>
              <ul>
                {item.rejection_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {item.also_on.length > 0 && (
          <div className="also-on-row">
            <span>También publicado en:</span>
            {item.also_on.map((lnk) => (
              <a
                key={lnk.url}
                href={lnk.url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={() => onBeforeOpenExternal(item.canonical_id)}
              >
                {lnk.source_name}
              </a>
            ))}
          </div>
        )}

        <div className="actions-area">
          <a
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className="cta-primary"
            onClick={() => onBeforeOpenExternal(item.canonical_id)}
          >
            Ver publicación y fotos <ExternalLink size={17} />
          </a>

          <div className="actions-pair">
            <button
              type="button"
              className={`action-btn ${isFavorite ? 'fav-active' : ''}`}
              onClick={() => onToggleFavorite(item.canonical_id)}
            >
              <Heart size={17} fill={isFavorite ? 'currentColor' : 'none'} />
              {isFavorite ? 'Te interesa' : 'Me interesa'}
            </button>

            <button
              type="button"
              className={`action-btn ${isDiscarded ? 'discard-active' : ''}`}
              onClick={() => onToggleDiscard(item.canonical_id)}
            >
              {isDiscarded ? (
                <>
                  <RotateCcw size={17} /> Restaurar
                </>
              ) : (
                <>
                  <Trash2 size={17} /> Descartar
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}
