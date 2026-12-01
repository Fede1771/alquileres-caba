/**
 * Sincronizador gratuito ($0/mes) de marcas "Me interesa" y "Descartar" entre pareja.
 *
 * Despliegue:
 * 1. Ir a https://script.google.com -> Nuevo proyecto.
 * 2. Pegar este archivo completo.
 * 3. Configurar SHARED_PIN en Configuración del proyecto -> Propiedades del script
 *    (clave: SHARED_PIN, valor: el PIN que elijan) o cambiar DEFAULT_PIN abajo antes de publicar.
 * 4. Implementar -> Nueva implementación -> Aplicación web:
 *    - Ejecutar como: Yo
 *    - Quién tiene acceso: Cualquier persona
 * 5. Copiar la URL /exec y pegarla en el botón "Fuentes y Sync" de la web.
 */

const DEFAULT_PIN = 'cambia-este-pin';
const STATE_KEY = 'COUPLE_MARKS_STATE_V1';

function getExpectedPin_() {
  const props = PropertiesService.getScriptProperties();
  return props.getProperty('SHARED_PIN') || DEFAULT_PIN;
}

function jsonOutput_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  const pin = (e && e.parameter && e.parameter.pin) || '';
  if (pin !== getExpectedPin_()) {
    return jsonOutput_({ ok: false, error: 'PIN incorrecto' });
  }
  const raw = PropertiesService.getScriptProperties().getProperty(STATE_KEY);
  const state = raw ? JSON.parse(raw) : { favorites: [], discarded: [], updatedAt: '' };
  return jsonOutput_({ ok: true, state: state });
}

function doPost(e) {
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (body.pin !== getExpectedPin_()) {
      return jsonOutput_({ ok: false, error: 'PIN incorrecto' });
    }
    const incoming = body.state || {};
    const clean = {
      favorites: Array.isArray(incoming.favorites) ? incoming.favorites : [],
      discarded: Array.isArray(incoming.discarded) ? incoming.discarded : [],
      maxBudgetArs:
        typeof incoming.maxBudgetArs === 'number' && incoming.maxBudgetArs >= 200000
          ? incoming.maxBudgetArs
          : undefined,
      updatedAt: String(incoming.updatedAt || new Date().toISOString()),
    };
    PropertiesService.getScriptProperties().setProperty(STATE_KEY, JSON.stringify(clean));
    return jsonOutput_({ ok: true, state: clean });
  } catch (err) {
    return jsonOutput_({ ok: false, error: String(err) });
  }
}
