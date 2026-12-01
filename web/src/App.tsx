import { useEffect, useMemo, useState } from 'react';
import { Theme } from '@astryxdesign/core/theme';
import { LayerProvider } from '@astryxdesign/core/Layer';
import { Button } from '@astryxdesign/core/Button';
import { useToast } from '@astryxdesign/core/Toast';
import { AlertTriangle, Footprints, RefreshCw, SlidersHorizontal, Sparkles } from 'lucide-react';
import { defaultThemeSlug, themes } from '../astryx-themes';
import { ListingCard } from './components/ListingCard';
import { SourcesAndSyncSheet } from './components/SourcesAndSyncSheet';
import type {
  CoupleMarksState,
  Listing,
  ListingsPayload,
  StatusPayload,
  SyncConfig,
} from './types';
import { applyBudgetToListing } from './utils/budget';
import {
  consumeScrollPosition,
  decodeShareFragment,
  loadMarks,
  loadSyncConfig,
  mergeMarks,
  pullRemoteMarks,
  pushRemoteMarks,
  saveMarks,
  saveScrollPosition,
  saveSyncConfig,
} from './utils/storage';

type TabKey = 'cumple' | 'posibles' | 'favoritos' | 'descartados';

const ZONES = ['Todas', 'San Nicolás', 'Recoleta', 'Congreso', 'Microcentro'] as const;
const BUDGET_PRESETS = [850_000, 950_000, 1_100_000, 1_250_000, 1_400_000] as const;

function formatDateTime(iso: string | null): string {
  if (!iso) return 'Sin revisión exitosa registrada';
  try {
    return new Date(iso).toLocaleString('es-AR', {
      day: '2-digit',
      month: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

function FinderShell() {
  const showToast = useToast();
  const [payload, setPayload] = useState<ListingsPayload | null>(null);
  const [statusPayload, setStatusPayload] = useState<StatusPayload | null>(null);
  const [loadError, setLoadError] = useState<string>('');
  const [activeTab, setActiveTab] = useState<TabKey>('cumple');
  const [only10Min, setOnly10Min] = useState(false);
  const [onlyNew, setOnlyNew] = useState(false);
  const [onlyPriceChanged, setOnlyPriceChanged] = useState(false);
  const [zoneFilter, setZoneFilter] = useState<string>('Todas');
  const [showRejectedInPossible, setShowRejectedInPossible] = useState(false);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);

  const [marks, setMarks] = useState<CoupleMarksState>(() => loadMarks());
  const [syncCfg, setSyncCfg] = useState<SyncConfig>(() => loadSyncConfig());
  const [syncMsg, setSyncMsg] = useState('');

  const defaultBudget = payload?.default_max_budget_ars ?? 950_000;
  const fetchCeiling = payload?.fetch_ceiling_ars ?? 1_400_000;
  const activeBudget = marks.maxBudgetArs ?? defaultBudget;

  // Load daily generated JSON + process optional pairing hash
  useEffect(() => {
    const base = import.meta.env.BASE_URL || '/';
    Promise.all([
      fetch(`${base}data/listings.json`, { cache: 'no-store' }).then((r) => {
        if (!r.ok) throw new Error(`No se pudo cargar listings.json (${r.status})`);
        return r.json() as Promise<ListingsPayload>;
      }),
      fetch(`${base}data/status.json`, { cache: 'no-store' }).then((r) => {
        if (!r.ok) throw new Error(`No se pudo cargar status.json (${r.status})`);
        return r.json() as Promise<StatusPayload>;
      }),
    ])
      .then(([lData, sData]) => {
        setPayload(lData);
        setStatusPayload(sData);
        // Restore scroll position after returning from external portal
        const saved = consumeScrollPosition();
        if (saved) {
          if (
            saved.tab === 'cumple' ||
            saved.tab === 'posibles' ||
            saved.tab === 'favoritos' ||
            saved.tab === 'descartados'
          ) {
            setActiveTab(saved.tab);
          }
          requestAnimationFrame(() => {
            window.scrollTo({ top: saved.y, behavior: 'instant' as ScrollBehavior });
          });
        }
      })
      .catch((err) => setLoadError(String(err)));

    // Handle pairing fragment (#pair=...)
    const shared = decodeShareFragment(window.location.hash);
    if (shared) {
      if (shared.sync && shared.sync.endpointUrl && shared.sync.pin) {
        saveSyncConfig(shared.sync);
        setSyncCfg(shared.sync);
        setSyncMsg('Configuración compartida importada.');
      }
      if (shared.marks) {
        setMarks((prev) => {
          const merged = {
            favorites: Array.from(new Set([...prev.favorites, ...shared.marks!.favorites])),
            discarded: Array.from(new Set([...prev.discarded, ...shared.marks!.discarded])),
            updatedAt: new Date().toISOString(),
          };
          saveMarks(merged);
          return merged;
        });
        setSyncMsg('Favoritos compartidos combinados.');
      }
      history.replaceState(null, '', window.location.pathname + window.location.search);
    }
  }, []);

  // Auto-pull remote couple marks when Apps Script sync is configured
  useEffect(() => {
    if (!syncCfg.endpointUrl || !syncCfg.pin) return;
    pullRemoteMarks(syncCfg)
      .then((remote) => {
        if (!remote) return;
        setMarks((prev) => {
          const merged = mergeMarks(prev, remote);
          saveMarks(merged);
          return merged;
        });
        setSyncMsg('Sincronizado con tu pareja.');
      })
      .catch(() => {
        setSyncMsg('No se pudo sincronizar con Apps Script (usando copia local).');
      });
  }, [syncCfg]);

  const updateAndSyncMarks = (next: CoupleMarksState) => {
    setMarks(next);
    saveMarks(next);
    if (syncCfg.endpointUrl && syncCfg.pin) {
      pushRemoteMarks(syncCfg, next)
        .then(() => setSyncMsg('Guardado y sincronizado.'))
        .catch(() => setSyncMsg('Guardado en este celular (error al subir).'));
    }
  };

  const toggleFavorite = (id: string) => {
    const isFav = marks.favorites.includes(id);
    const next: CoupleMarksState = {
      favorites: isFav
        ? marks.favorites.filter((x) => x !== id)
        : [...marks.favorites, id],
      discarded: marks.discarded.filter((x) => x !== id),
      updatedAt: new Date().toISOString(),
    };
    updateAndSyncMarks(next);
    showToast({
      body: isFav ? 'Quitado de Me interesa' : 'Guardado en Me interesa',
      autoHideDuration: 2500,
    });
  };

  const toggleDiscard = (id: string) => {
    const isDisc = marks.discarded.includes(id);
    const next: CoupleMarksState = {
      favorites: marks.favorites.filter((x) => x !== id),
      discarded: isDisc
        ? marks.discarded.filter((x) => x !== id)
        : [...marks.discarded, id],
      updatedAt: new Date().toISOString(),
    };
    updateAndSyncMarks(next);
    showToast({
      body: isDisc ? 'Departamento restaurado' : 'Departamento descartado',
      autoHideDuration: 3500,
      endContent: (
        <Button
          size="sm"
          variant="ghost"
          label="Deshacer"
          onClick={() => updateAndSyncMarks(marks)}
        />
      ),
    });
  };

  const favSet = useMemo(() => new Set(marks.favorites), [marks.favorites]);
  const discSet = useMemo(() => new Set(marks.discarded), [marks.discarded]);

  const evaluatedListings = useMemo(() => {
    const raw = payload?.listings ?? [];
    return raw.map((x) => applyBudgetToListing(x, activeBudget));
  }, [payload, activeBudget]);

  const dynamicCounts = useMemo(() => {
    const cumple = evaluatedListings.filter((x) => x.overall_status === 'cumple').length;
    const posible = evaluatedListings.filter((x) => x.overall_status === 'posible_candidato').length;
    const noCumple = evaluatedListings.filter((x) => x.overall_status === 'no_cumple').length;
    const nuevosRelevantes = evaluatedListings.filter(
      (x) => x.is_new && x.overall_status !== 'no_cumple'
    ).length;
    return { cumple, posible, noCumple, nuevosRelevantes };
  }, [evaluatedListings]);

  const tabCounts = useMemo(() => {
    return {
      cumple: evaluatedListings.filter(
        (x) => x.overall_status === 'cumple' && !discSet.has(x.canonical_id)
      ).length,
      posibles: evaluatedListings.filter(
        (x) => x.overall_status === 'posible_candidato' && !discSet.has(x.canonical_id)
      ).length,
      favoritos: evaluatedListings.filter((x) => favSet.has(x.canonical_id)).length,
      descartados: evaluatedListings.filter((x) => discSet.has(x.canonical_id)).length,
    };
  }, [evaluatedListings, favSet, discSet]);

  const visibleListings = useMemo(() => {
    let filtered: Listing[] = [];
    if (activeTab === 'cumple') {
      filtered = evaluatedListings.filter(
        (x) => x.overall_status === 'cumple' && !discSet.has(x.canonical_id)
      );
    } else if (activeTab === 'posibles') {
      filtered = evaluatedListings.filter(
        (x) =>
          (x.overall_status === 'posible_candidato' ||
            (showRejectedInPossible && x.overall_status === 'no_cumple')) &&
          !discSet.has(x.canonical_id)
      );
    } else if (activeTab === 'favoritos') {
      filtered = evaluatedListings.filter((x) => favSet.has(x.canonical_id));
    } else {
      filtered = evaluatedListings.filter((x) => discSet.has(x.canonical_id));
    }

    if (only10Min) filtered = filtered.filter((x) => x.within_10min);
    if (onlyNew) filtered = filtered.filter((x) => x.is_new);
    if (onlyPriceChanged) filtered = filtered.filter((x) => Boolean(x.price_change));
    if (zoneFilter !== 'Todas') filtered = filtered.filter((x) => x.zone_display === zoneFilter);
    return filtered;
  }, [
    evaluatedListings,
    activeTab,
    only10Min,
    onlyNew,
    onlyPriceChanged,
    zoneFilter,
    showRejectedInPossible,
    favSet,
    discSet,
  ]);

  const handleBudgetChange = (nextBudget: number) => {
    const clamped = Math.max(300_000, Math.min(3_000_000, Math.round(nextBudget)));
    updateAndSyncMarks({
      ...marks,
      maxBudgetArs: clamped,
      updatedAt: new Date().toISOString(),
    });
  };

  const failedSources = useMemo(
    () =>
      (statusPayload?.sources ?? []).filter(
        (s) => s.integrated && (s.status === 'error' || s.status === 'blocked')
      ),
    [statusPayload]
  );

  const handleSaveSync = async (cfg: SyncConfig) => {
    setSyncCfg(cfg);
    saveSyncConfig(cfg);
    if (!cfg.endpointUrl || !cfg.pin) {
      setSyncMsg('Sincronización remota desactivada (solo guardado local).');
      return;
    }
    try {
      const remote = await pullRemoteMarks(cfg);
      const merged = remote ? mergeMarks(marks, remote) : marks;
      await pushRemoteMarks(cfg, merged);
      setMarks(merged);
      saveMarks(merged);
      setSyncMsg('Conectado y sincronizado correctamente.');
    } catch (err) {
      setSyncMsg(`Error al conectar: ${String(err)}`);
    }
  };

  const handleCopyPairLink = (url: string) => {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(url).then(() => {
        showToast({ body: 'Link copiado para enviarle a tu pareja', autoHideDuration: 3000 });
      });
    } else {
      setSyncMsg(url);
    }
  };

  return (
    <div className="app-shell">
      <header className="masthead">
        <div className="masthead-top">
          <div style={{ minWidth: 0 }}>
            <h1 className="brand-title">Alquileres CABA</h1>
            <div className="brand-sub-row">
              <p className="brand-sub">
                3 ambientes · hasta{' '}
                <span className="mono">${activeBudget.toLocaleString('es-AR')}</span>/mes
              </p>
              <button
                type="button"
                className="budget-trigger"
                aria-expanded={budgetOpen}
                onClick={() => setBudgetOpen((v) => !v)}
              >
                {budgetOpen ? 'Cerrar tope' : 'Cambiar tope'}
              </button>
            </div>
          </div>
          <div className="masthead-action">
            <Button
              variant="secondary"
              size="md"
              icon={<SlidersHorizontal size={16} />}
              label="Fuentes"
              onClick={() => setSheetOpen(true)}
            />
          </div>
        </div>

        {budgetOpen && (
          <div className="budget-panel" role="region" aria-label="Ajustar presupuesto mensual">
            <div className="budget-panel-head">
              <span>Tope total (alquiler + expensas)</span>
              {activeBudget !== defaultBudget && (
                <button
                  type="button"
                  className="text-toggle"
                  onClick={() => handleBudgetChange(defaultBudget)}
                >
                  Volver a ${defaultBudget.toLocaleString('es-AR')}
                </button>
              )}
            </div>
            <div className="budget-stepper">
              <button
                type="button"
                className="budget-step-btn"
                onClick={() => handleBudgetChange(activeBudget - 50_000)}
              >
                -$50k
              </button>
              <input
                type="number"
                className="budget-input"
                aria-label="Monto máximo mensual en pesos argentinos"
                step={25000}
                min={300000}
                max={3000000}
                value={activeBudget}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  if (Number.isFinite(val) && val >= 300_000) {
                    handleBudgetChange(val);
                  }
                }}
              />
              <button
                type="button"
                className="budget-step-btn"
                onClick={() => handleBudgetChange(activeBudget + 50_000)}
              >
                +$50k
              </button>
            </div>
            <div className="budget-presets">
              {BUDGET_PRESETS.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  className={`chip ${activeBudget === preset ? 'active' : ''}`}
                  onClick={() => handleBudgetChange(preset)}
                >
                  ${(preset / 1000).toLocaleString('es-AR')}k
                </button>
              ))}
            </div>
            {activeBudget > fetchCeiling && (
              <p className="budget-note">
                El relevamiento diario actual trae avisos hasta ${fetchCeiling.toLocaleString('es-AR')}. Para ampliar la búsqueda automática en los portales, ajustá `MAX_TOTAL_ARS` en GitHub Actions.
              </p>
            )}
          </div>
        )}

        <div className="masthead-meta">
          {payload && (
            <span className="pill pill-new">
              <Sparkles size={12} />
              {payload.is_initial_selection
                ? `Selección inicial (${dynamicCounts.nuevosRelevantes})`
                : `Nuevos de hoy: ${dynamicCounts.nuevosRelevantes}`}
            </span>
          )}
          <span>
            Última revisión exitosa:{' '}
            <strong className="mono">
              {formatDateTime(statusPayload?.last_successful_check ?? null)}
            </strong>
          </span>
        </div>

        {failedSources.length > 0 && (
          <div className="alert-banner" role="alert">
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>Atención:</strong> fallaron fuentes activas (
              {failedSources.map((s) => s.source_name).join(', ')}). No lo tomes como “sin
              novedades”.{' '}
              <button type="button" onClick={() => setSheetOpen(true)}>
                Ver detalle
              </button>
            </div>
          </div>
        )}
      </header>

      <nav className="tabs-bar" aria-label="Categorías de departamentos">
        <button
          type="button"
          className={`tab-btn ${activeTab === 'cumple' ? 'active' : ''}`}
          onClick={() => setActiveTab('cumple')}
        >
          <span>Confirmados</span>
          <span className="tab-count mono">{tabCounts.cumple}</span>
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === 'posibles' ? 'active' : ''}`}
          onClick={() => setActiveTab('posibles')}
        >
          <span>Posibles</span>
          <span className="tab-count mono">{tabCounts.posibles}</span>
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === 'favoritos' ? 'active' : ''}`}
          onClick={() => setActiveTab('favoritos')}
        >
          <span>Me interesa</span>
          <span className="tab-count mono">{tabCounts.favoritos}</span>
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === 'descartados' ? 'active' : ''}`}
          onClick={() => setActiveTab('descartados')}
        >
          <span>Descartados</span>
          <span className="tab-count mono">{tabCounts.descartados}</span>
        </button>
      </nav>

      <div className="filters-wrap">
        <button
          type="button"
          className={`chip gold ${only10Min ? 'active' : ''}`}
          onClick={() => setOnly10Min((v) => !v)}
        >
          <Footprints size={14} /> ≤ 10 min
        </button>
        <button
          type="button"
          className={`chip ${onlyNew ? 'active' : ''}`}
          onClick={() => setOnlyNew((v) => !v)}
        >
          Nuevos
        </button>
        <button
          type="button"
          className={`chip ${onlyPriceChanged ? 'active' : ''}`}
          onClick={() => setOnlyPriceChanged((v) => !v)}
        >
          <RefreshCw size={13} /> Precio
        </button>
        {ZONES.map((z) => (
          <button
            key={z}
            type="button"
            className={`chip ${zoneFilter === z ? 'active' : ''}`}
            onClick={() => setZoneFilter(z)}
          >
            {z}
          </button>
        ))}
        {activeTab === 'posibles' && dynamicCounts.noCumple > 0 && (
          <button
            type="button"
            className={`chip ${showRejectedInPossible ? 'active' : ''}`}
            onClick={() => setShowRejectedInPossible((v) => !v)}
          >
            Ver no cumple ({dynamicCounts.noCumple})
          </button>
        )}
      </div>

      {loadError && (
        <div className="empty-state">
          <p>{loadError}</p>
        </div>
      )}

      {!loadError && !payload && (
        <div className="empty-state">
          <p>Cargando departamentos...</p>
        </div>
      )}

      {payload && visibleListings.length === 0 && (
        <div className="empty-state">
          <p style={{ margin: '0 0 8px', fontWeight: 700, color: 'var(--ink-primary)' }}>
            No hay avisos en esta vista con los filtros actuales.
          </p>
          <p style={{ margin: '0 0 14px', fontSize: 14 }}>
            {activeTab === 'cumple' && tabCounts.posibles > 0
              ? `Hay ${tabCounts.posibles} posibles candidatos que cumplen lo publicado y solo requieren consultar algún dato puntual.`
              : 'Probá limpiando los filtros o revisando otra pestaña.'}
          </p>
          {activeTab === 'cumple' && tabCounts.posibles > 0 && (
            <Button
              variant="primary"
              size="md"
              label={`Ver ${tabCounts.posibles} posibles candidatos`}
              onClick={() => setActiveTab('posibles')}
            />
          )}
        </div>
      )}

      <main className="cards-stack">
        {visibleListings.map((item) => (
          <ListingCard
            key={item.canonical_id}
            item={item}
            isFavorite={favSet.has(item.canonical_id)}
            isDiscarded={discSet.has(item.canonical_id)}
            onToggleFavorite={toggleFavorite}
            onToggleDiscard={toggleDiscard}
            onBeforeOpenExternal={(id) => saveScrollPosition(activeTab, id)}
          />
        ))}
      </main>

      <SourcesAndSyncSheet
        isOpen={sheetOpen}
        onOpenChange={setSheetOpen}
        sources={statusPayload?.sources ?? []}
        syncConfig={syncCfg}
        marks={marks}
        syncStatusMsg={syncMsg}
        onSaveSyncConfig={handleSaveSync}
        onCopyPairLink={handleCopyPairLink}
      />
    </div>
  );
}

export default function App() {
  return (
    <Theme theme={themes[defaultThemeSlug]} mode="light">
      <LayerProvider>
        <FinderShell />
      </LayerProvider>
    </Theme>
  );
}
