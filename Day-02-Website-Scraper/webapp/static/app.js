// Dashboard controls and job polling; no credentials are stored in the browser.
const $ = id => document.getElementById(id);
const form = $('form');
let selectedSheet = '';
let activeProductJob = '';
let savedReportJob = null;
let googleConnected = false;

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed.');
  return data;
}
const post = (path, data) => api(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
function message(text) { $('form-error').textContent = text; }
function status(text, state='') { $('status').textContent=text; $('status').dataset.state=state; }

function showDestination() {
  $('google-options').hidden = $('destination').value !== 'google';
  $('notion-options').hidden = $('destination').value !== 'notion';
}
$('destination').addEventListener('change', showDestination);
function showMode() {
  const product=$('mode').value==='product';
  $('general-inputs').hidden=product; $('product-inputs').hidden=!product;
  $('demo-label').hidden=product;
  if (product) $('demo').checked=false;
  $('url').required=!product && !$('demo').checked;
  $('product-urls').required=product;
}
$('mode').addEventListener('change', showMode);
$('demo').addEventListener('change', showMode);

async function refreshConfig() {
  const config = await api('/api/config');
  googleConnected = config.google_connected;
  $('google-state').textContent = config.google_connected ? 'Google account connected for this session.' : config.google_configured ? 'Connect your Google account to access spreadsheets.' : 'Add Google OAuth credentials to .env before connecting.';
  if (!config.notion_configured) $('notion-id').innerHTML = '<option value="">Add NOTION_TOKEN to .env first</option>';
}
$('check-sheet').addEventListener('click', async () => {
  try { message(''); const sheet = await post('/api/google/spreadsheet', {id:$('sheet-id').value.trim()}); selectedSheet=sheet.id; $('selected-sheet').textContent=`Selected: ${sheet.title}`; }
  catch (error) { message(error.message); }
});
$('create-sheet').addEventListener('click', async () => {
  try { message(''); const sheet=await post('/api/google/spreadsheets', {title:$('sheet-title').value.trim()}); selectedSheet=sheet.id; $('sheet-id').value=sheet.id; $('selected-sheet').textContent=`Created: ${sheet.title}`; }
  catch (error) { message(error.message); }
});
$('load-notion').addEventListener('click', async () => {
  try { message(''); const databases=await api('/api/notion/databases'); $('notion-id').replaceChildren(new Option('Select a database', ''), ...databases.map(item=>new Option(item.title || item.id,item.id))); if (!databases.length) message('No authorized databases found. Share a database with your Notion integration.'); }
  catch (error) { message(error.message); }
});

const productFields = {
  product_name: 'Product name', brand: 'Brand', asin_or_product_id: 'ASIN / Product ID',
  current_price: 'Current price', original_price: 'Original price', currency: 'Currency',
  discount_percentage: 'Discount', rating: 'Rating', review_count: 'Reviews',
  availability: 'Availability', seller: 'Seller', product_description: 'Description',
  main_image_url: 'Image', product_url: 'Product link', extraction_date: 'Extraction date',
};

function safeLink(value) {
  try {
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url : null;
  } catch {
    return null;
  }
}

function externalLink(url, label) {
  const link = document.createElement('a');
  link.href = url.href;
  link.textContent = label;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function displayValue(row, field) {
  const value = row[field];
  if (value == null || value === '') return 'Unavailable';
  if (['current_price', 'original_price'].includes(field) && typeof value === 'number') {
    const formatted = new Intl.NumberFormat(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2}).format(value);
    return row.currency ? `${row.currency} ${formatted}` : `${formatted} · currency unavailable`;
  }
  if (field === 'discount_percentage') return `${value}%`;
  if (field === 'review_count' && typeof value === 'number') return value.toLocaleString();
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function renderCards(rows) {
  const cards = $('product-cards');
  cards.replaceChildren();
  for (const row of rows) {
    const card = document.createElement('article');
    card.className = 'product-card';
    const visual = document.createElement('div');
    visual.className = 'product-visual';
    visual.textContent = 'Image unavailable';
    const imageUrl = safeLink(row.main_image_url);
    if (imageUrl?.protocol === 'https:') {
      const image = document.createElement('img');
      image.alt = row.product_name || 'Product image';
      image.loading = 'lazy';
      image.referrerPolicy = 'no-referrer';
      image.addEventListener('error', () => { visual.textContent = 'Image unavailable'; }, {once: true});
      visual.replaceChildren(image);
      image.src = imageUrl.href;
    }
    const content = document.createElement('div');
    const name = document.createElement('h3');
    name.textContent = displayValue(row, 'product_name');
    const facts = document.createElement('dl');
    for (const field of ['brand', 'asin_or_product_id', 'current_price', 'original_price',
                         'discount_percentage', 'rating', 'review_count', 'availability', 'seller']) {
      const group = document.createElement('div');
      const label = document.createElement('dt');
      const value = document.createElement('dd');
      label.textContent = productFields[field];
      value.textContent = displayValue(row, field);
      group.append(label, value);
      facts.append(group);
    }
    content.append(name, facts);
    const productUrl = safeLink(row.product_url);
    if (productUrl) {
      const link = externalLink(productUrl, 'View product');
      link.className = 'quiet-button';
      content.append(link);
    }
    card.append(visual, content);
    cards.append(card);
  }
}

function renderRows(rows, product) {
  const table=$('preview'); table.replaceChildren();
  if (!rows.length) { table.textContent='No rows returned.'; return; }
  const columns=product ? Object.keys(productFields) : [...new Set(rows.flatMap(row=>Object.keys(row)))];
  const head=document.createElement('thead'), header=document.createElement('tr');
  columns.forEach(key=>{const th=document.createElement('th');th.scope='col';th.textContent=productFields[key] || key.replaceAll('_',' ');header.append(th);});head.append(header);table.append(head);
  const body=document.createElement('tbody');
  for (const row of rows.slice(0, 100)) {
    const tr = document.createElement('tr');
    for (const key of columns) {
      const td = document.createElement('td');
      const url = ['url', 'product_url', 'main_image_url'].includes(key) ? safeLink(row[key]) : null;
      if (url) td.append(externalLink(url, key === 'main_image_url' ? 'View image' : 'View source'));
      else if (product && key === 'product_description') {
        const description = document.createElement('div');
        description.className = 'table-description';
        description.tabIndex = 0;
        description.setAttribute('aria-label', 'Product description');
        description.textContent = displayValue(row, key);
        td.append(description);
      }
      else td.textContent = displayValue(row, key);
      tr.append(td);
    }
    body.append(tr);
  }
  table.append(body);
}
async function showJob(id) {
  const job=await api(`/api/jobs/${id}`);
  savedReportJob = null;
  status(job.message, job.status);
  $('result').hidden=!['preview','ready','exporting','complete','report_failed','partial_export','export_uncertain'].includes(job.status);
  if (!$('result').hidden) {
    const product = job.rows.some(row => Object.hasOwn(row, 'product_name') && Object.hasOwn(row, 'product_url'));
    $('product-cards').hidden = !product;
    $('product-details').hidden = !product;
    if (product) {
      $('product-details').append($('table-wrap'));
      renderCards(job.rows);
    } else {
      $('product-details').after($('table-wrap'));
    }
    renderRows(job.rows, product); $('sample-label').hidden=!job.demo;
    activeProductJob=job.status==='ready' && job.destination==='notion'?id:'';
    $('export-product').hidden=!activeProductJob;
    $('export-product').textContent='Send to Notion';
    const reportable = product && !['preview','exporting'].includes(job.status);
    savedReportJob = reportable && !job.demo ? job : null;
    $('generate-sheets').hidden = !product;
    $('generate-sheets').disabled = !savedReportJob;
    $('report-status').textContent = product && job.demo ? 'Sample reports can be downloaded. Google Sheets export requires a saved, non-demo product run.' : '';
    $('open-sheets').hidden = !job.report_url;
    if (job.report_url) $('open-sheets').href = job.report_url;
    $('pdf-link').hidden = !reportable;
    if (reportable) $('pdf-link').href = `/api/jobs/${id}/pdf`;
    $('destination-link').hidden=!job.destination_url || Boolean(product && job.destination==='google');
    if (job.destination_url) {
      $('destination-link').href=job.destination_url;
      $('destination-link').textContent='Open destination';
      $('destination-link').className='quiet-button';
    }
    $('csv-link').href=`/api/jobs/${id}/csv`; $('csv-link').download=`extraction-${id}.csv`;
  }
  return job;
}
$('generate-sheets').addEventListener('click', async () => {
  const job = savedReportJob;
  if (!job) return;
  const sheetId = selectedSheet || job.report_sheet_id;
  if (!googleConnected || !sheetId) {
    $('destination').value = 'google';
    showDestination();
    $('report-status').textContent = !googleConnected ? 'Connect your Google account using the Google controls, then select or create a spreadsheet.' : 'Select or create a spreadsheet using the Google controls, then try again.';
    $('google-options').scrollIntoView({behavior: 'smooth', block: 'center'});
    if (googleConnected) $('sheet-id').focus();
    return;
  }
  // Reserve a tab during the click so popup blockers do not reject an async open.
  const reportTab = window.open('about:blank', '_blank');
  if (reportTab) reportTab.opener = null;
  $('generate-sheets').disabled = true;
  $('report-status').textContent = 'Generating the Google Sheets report…';
  try {
    const result = await post(`/api/jobs/${job.id}/report`, {sheet_id: sheetId});
    const url = safeLink(result.url);
    if (!url || url.protocol !== 'https:' || url.hostname !== 'docs.google.com') throw new Error('The report returned an invalid Google Sheets link.');
    if (reportTab) reportTab.location.replace(url.href);
    if (savedReportJob?.id === job.id) {
      $('open-sheets').href = result.url;
      $('open-sheets').hidden = false;
      $('report-status').textContent = reportTab ? 'Report opened in a new tab.' : 'Report ready. Use the link below to open it; your browser blocked the new tab.';
    }
  } catch (error) {
    if (reportTab) reportTab.close();
    if (savedReportJob?.id === job.id) $('report-status').textContent = error.message;
  } finally {
    $('generate-sheets').disabled = false;
  }
});
$('export-product').addEventListener('click', async()=>{
  if (!activeProductJob) return;
  const id = activeProductJob;
  $('export-product').disabled = true;
  message('');
  status('Preparing your report…');
  try {
    await post(`/api/jobs/${id}/export`, {});
    await showJob(id);
    await refreshHistory();
  } catch (error) {
    message(error.message);
  } finally {
    $('export-product').disabled = false;
  }
});
async function refreshHistory() {
  const jobs=await api('/api/history'); const container=$('history');container.replaceChildren();
  if (!jobs.length) {container.textContent='No extractions yet.';return;}
  const labels = {ready: 'Ready for review', report_failed: 'Report not generated',
                  partial_export: 'Partially exported - check destination', export_uncertain: 'Export uncertain - check destination',
                  complete: 'Complete', extracting: 'Extracting', exporting: 'Sending',
                  queued: 'Waiting', preview: 'Preparing preview', failed: 'Failed'};
  for (const job of jobs) {
    const item = document.createElement('div');
    item.className = 'history-item';
    const button = document.createElement('button');
    const source = safeLink(job.url);
    button.textContent = job.demo ? 'Sample business data' : job.product_name || source?.hostname || 'Saved extraction';
    if (job.product_name && job.row_count > 1) button.textContent += ` (+${job.row_count - 1} more)`;
    button.addEventListener('click', () => showJob(job.id).catch(error => message(error.message)));
    const state = document.createElement('span');
    state.textContent = labels[job.status] || job.status;
    item.append(button, state);
    if (!job.demo && source) item.append(externalLink(source, 'Source page'));
    container.append(item);
  }
}
form.addEventListener('submit', async event=>{
  event.preventDefault(); message('');
  try {
    const mapping=$('mapping').value.trim()?JSON.parse($('mapping').value):{};
    const destination=$('destination').value;
    const mode=$('mode').value;
    const urls=$('product-urls').value.split(/\r?\n/).map(url=>url.trim()).filter(Boolean);
    const payload={mode,urls,url:$('url').value.trim(),prompt:$('prompt').value.trim(),formats:[...document.querySelectorAll('input[name=format]:checked')].map(input=>input.value),destination,destination_id:destination==='google'?selectedSheet:destination==='notion'?$('notion-id').value:'',mapping,demo:$('demo').checked};
    const job=await post('/api/jobs',payload);form.querySelector('.primary').disabled=true;
    const poll=async()=>{try{const current=await showJob(job.id);await refreshHistory();if (!['complete','failed','ready','report_failed','partial_export','export_uncertain'].includes(current.status)) setTimeout(poll,700);else form.querySelector('.primary').disabled=false;}catch(error){message(error.message);form.querySelector('.primary').disabled=false;}};poll();
  } catch(error) {message(error.message);}
});
refreshConfig().catch(error=>message(error.message));refreshHistory().catch(error=>message(error.message));
