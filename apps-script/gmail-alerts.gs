/**
 * Opcional ($0/mes): Lector automático de alertas oficiales por mail (Argenprop, Zonaprop, Mercado Libre, Cabaprop, etc.)
 *
 * Cómo funciona sin eludir bloqueos:
 * 1. En los portales que quieras (Argenprop, Zonaprop, Mercado Libre, Cabaprop, Properati, RE/MAX),
 *    activás su "Guardar búsqueda / Recibir alertas por mail" hacia tu Gmail.
 * 2. Creás un filtro en Gmail para esos remitentes que les aplique la etiqueta "AlquileresCABA"
 *    (opcional: "Omitir recibidos" para no llenar tu bandeja).
 * 3. Creás un proyecto en https://script.google.com con este código, configurás en Propiedades del Script:
 *    - GITHUB_TOKEN: Personal Access Token fino (solo permiso Contents: Write en este repo).
 *    - GITHUB_REPO: "Fede1771/alquileres-caba"
 * 4. Agregás un activador diario (ej. 08:30 hs) sobre syncGmailAlertsToGitHub.
 *    A las 09:00 hs GitHub Actions procesa esos avisos junto con Inmoclick y Mudafy.
 */

const GMAIL_LABEL = 'AlquileresCABA';
const TARGET_PATH = 'data/gmail_alerts.json';

function syncGmailAlertsToGitHub() {
  const props = PropertiesService.getScriptProperties();
  const token = props.getProperty('GITHUB_TOKEN');
  const repo = props.getProperty('GITHUB_REPO') || 'Fede1771/alquileres-caba';
  if (!token) throw new Error('Falta configurar GITHUB_TOKEN en Propiedades del script.');

  const label = GmailApp.getUserLabelByName(GMAIL_LABEL);
  if (!label) return;

  const threads = label.getThreads(0, 30);
  const seenUrls = {};
  const alerts = [];

  for (const thread of threads) {
    const msgs = thread.getMessages();
    for (const msg of msgs) {
      const from = (msg.getFrom() || '').toLowerCase();
      const subj = msg.getSubject() || '';
      const html = msg.getBody() || '';
      const text = msg.getPlainBody() || '';
      const portal = detectPortal_(from, subj);
      const urls = extractPropertyUrls_(html + '\n' + text);

      for (const u of urls) {
        if (seenUrls[u]) continue;
        seenUrls[u] = true;
        const priceMatch = (subj + ' ' + text).match(/\$\s?([\d\.]{5,10})/);
        const rentArs = priceMatch ? parseInt(priceMatch[1].replace(/\./g, ''), 10) : null;
        alerts.push({
          portal: portal,
          url: u,
          title: subj.slice(0, 120),
          rent_ars: rentArs,
          currency: 'ARS',
          snippet: text.replace(/\s+/g, ' ').slice(0, 320),
          received_at: msg.getDate().toISOString(),
        });
      }
    }
  }

  pushJsonToGitHub_(repo, token, TARGET_PATH, {
    updated_at: new Date().toISOString(),
    alerts: alerts.slice(0, 120),
  });
}

function detectPortal_(from, subj) {
  const s = from + ' ' + subj.toLowerCase();
  if (s.includes('argenprop')) return 'Argenprop';
  if (s.includes('zonaprop')) return 'Zonaprop';
  if (s.includes('mercadolibre')) return 'Mercado Libre Inmuebles';
  if (s.includes('cabaprop')) return 'Cabaprop';
  if (s.includes('properati')) return 'Properati';
  if (s.includes('remax')) return 'RE/MAX Argentina';
  if (s.includes('clarin')) return 'Inmuebles Clarín';
  return 'Alerta oficial';
}

function extractPropertyUrls_(body) {
  const re = /https?:\/\/[^\s"'<>]+/g;
  const matches = body.match(re) || [];
  const keep = [];
  for (const raw of matches) {
    const u = raw.replace(/[),.;]+$/, '');
    if (
      /argenprop\.com\/propiedad|zonaprop\.com\.ar\/propiedades|mercadolibre\.com\.ar\/MLA-|cabaprop\.com\.ar\/propiedad|properati\.com\.ar\/detalle|remax\.com\.ar\/listings/i.test(u)
    ) {
      keep.push(u.split('?')[0]);
    }
  }
  return keep;
}

function pushJsonToGitHub_(repo, token, path, dataObj) {
  const apiUrl = 'https://api.github.com/repos/' + repo + '/contents/' + path;
  const headers = {
    Authorization: 'Bearer ' + token,
    Accept: 'application/vnd.github+json',
  };
  let sha = null;
  const getResp = UrlFetchApp.fetch(apiUrl, { headers: headers, muteHttpExceptions: true });
  if (getResp.getResponseCode() === 200) {
    sha = JSON.parse(getResp.getContentText()).sha;
  }
  const content = Utilities.base64Encode(JSON.stringify(dataObj, null, 2), Utilities.Charset.UTF_8);
  const payload = {
    message: 'chore: actualizar alertas oficiales de Gmail',
    content: content,
  };
  if (sha) payload.sha = sha;

  UrlFetchApp.fetch(apiUrl, {
    method: 'put',
    contentType: 'application/json',
    headers: headers,
    payload: JSON.stringify(payload),
  });
}
