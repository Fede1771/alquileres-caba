import { useState } from 'react';
import { BottomSheet } from '@astryxdesign/core/BottomSheet';
import { Button } from '@astryxdesign/core/Button';
import type { CoupleMarksState, SourceStatus, SyncConfig } from '../types';
import { encodeShareFragment } from '../utils/storage';

interface Props {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  sources: SourceStatus[];
  syncConfig: SyncConfig;
  marks: CoupleMarksState;
  syncStatusMsg: string;
  onSaveSyncConfig: (cfg: SyncConfig) => Promise<void>;
  onCopyPairLink: (url: string) => void;
}

const STATUS_LABELS: Record<SourceStatus['status'], string> = {
  ok: 'Activa',
  partial: 'Parcial',
  blocked: 'Bloqueada (WAF/API)',
  error: 'Error',
  not_integrated: 'Sin feed público',
};

export function SourcesAndSyncSheet({
  isOpen,
  onOpenChange,
  sources,
  syncConfig,
  marks,
  syncStatusMsg,
  onSaveSyncConfig,
  onCopyPairLink,
}: Props) {
  const [endpointUrl, setEndpointUrl] = useState(syncConfig.endpointUrl);
  const [pin, setPin] = useState(syncConfig.pin);
  const [saving, setSaving] = useState(false);

  const integratedSources = sources.filter((s) => s.integrated);
  const externalSources = sources.filter((s) => !s.integrated);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await onSaveSyncConfig({ endpointUrl: endpointUrl.trim(), pin: pin.trim() });
    } finally {
      setSaving(false);
    }
  };

  const handleShare = () => {
    const base = window.location.origin + window.location.pathname;
    const frag = encodeShareFragment(
      { endpointUrl: endpointUrl.trim(), pin: pin.trim() },
      marks
    );
    onCopyPairLink(base + frag);
  };

  return (
    <BottomSheet
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      label="Fuentes y sincronización en pareja"
      height="tall"
    >
      <div className="sheet-stack">
        <section className="sheet-section">
          <h3>Compartir marcas entre los dos ($0)</h3>
          <p className="sheet-help">
            Tus marcas (“Me interesa” y “Descartar”) siempre se guardan en este celular.
            Para sincronizarlas automáticamente entre vos y tu pareja sin cuentas ni pagos,
            pegá la URL de tu Google Apps Script y un PIN compartido.
          </p>

          <form onSubmit={handleSave}>
            <div className="field-group">
              <label htmlFor="sync-url">URL de Apps Script (opcional)</label>
              <input
                id="sync-url"
                type="url"
                placeholder="https://script.google.com/macros/s/.../exec"
                value={endpointUrl}
                onChange={(e) => setEndpointUrl(e.target.value)}
              />
            </div>

            <div className="field-group">
              <label htmlFor="sync-pin">PIN compartido</label>
              <input
                id="sync-pin"
                type="password"
                placeholder="Ej: colon2026"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={saving}
                label="Guardar y sincronizar"
              />
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={handleShare}
                label="Copiar link para mi pareja"
              />
            </div>
          </form>

          {syncStatusMsg && (
            <p style={{ marginTop: 8, fontSize: 13, color: 'var(--ink-secondary)' }}>
              {syncStatusMsg}
            </p>
          )}
        </section>

        <section className="sheet-section">
          <h3>Guardar como app en el celular</h3>
          <p className="sheet-help">
            <strong>Android (Chrome):</strong> tocá el menú ⋮ y elegí “Agregar a pantalla de inicio”.
            <br />
            <strong>iPhone (Safari):</strong> tocá Compartir ↑ y elegí “Agregar a inicio”.
          </p>
        </section>

        <section className="sheet-section">
          <h3>Fuentes integradas ({integratedSources.length})</h3>
          {integratedSources.map((s) => (
            <div key={s.source_id} className="source-row">
              <div className="source-row-head">
                <strong>{s.source_name}</strong>
                <span className="pill pill-source">{STATUS_LABELS[s.status]}</span>
              </div>
              <p style={{ margin: '0 0 4px', color: 'var(--ink-secondary)' }}>{s.message}</p>
              <a href={s.manual_search_url} target="_blank" rel="noopener noreferrer">
                Abrir búsqueda manual ↗
              </a>
            </div>
          ))}
        </section>

        <section className="sheet-section" style={{ borderBottom: 'none' }}>
          <h3>Portales no integrados ({externalSources.length})</h3>
          <p className="sheet-help">
            Por respeto a protecciones anti-bot o falta de feed público no se consultan
            automáticamente; podés abrirlos en un toque si querés revisar alguno a mano:
          </p>
          {externalSources.map((s) => (
            <div key={s.source_id} className="source-row">
              <div className="source-row-head">
                <strong>{s.source_name}</strong>
                <span className="pill pill-source">{STATUS_LABELS[s.status]}</span>
              </div>
              <p style={{ margin: '0 0 4px', color: 'var(--ink-muted)' }}>{s.message}</p>
              <a href={s.manual_search_url} target="_blank" rel="noopener noreferrer">
                Revisar manualmente ↗
              </a>
            </div>
          ))}
        </section>
      </div>
    </BottomSheet>
  );
}
