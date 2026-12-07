// VRX Docbay: originals from an isolated R2 bucket; no upload or ZIP routes.
export default { async fetch(request, env) {
 const url = new URL(request.url);
 if (url.pathname.startsWith('/files/')) return serveFile(request,env,url);
 return env.ASSETS.fetch(request);
}};
const TYPES={pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',webp:'image/webp',mp4:'video/mp4',txt:'text/plain; charset=utf-8',md:'text/plain; charset=utf-8',json:'application/json',css:'text/css; charset=utf-8'};
async function serveFile(request, env, url) {
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    return new Response('Method not allowed', { status: 405, headers: { Allow: 'GET, HEAD' } });
  }
  let key;
  try {
    key = decodeURIComponent(url.pathname.slice('/files/'.length));
  } catch {
    return new Response('Bad request', { status: 400 });
  }
  if (!key || key.includes('..')) return new Response('Not found', { status: 404 });
  const index = await env.ASSETS.fetch(new URL('/file-index.json', url.origin));
  if (!index.ok) return new Response('Catalog unavailable', {status:503});
  const allowed = (await index.json()).keys;
  if (!allowed.includes(key)) {
    const replacementIndex = await env.ASSETS.fetch(new URL('/replacement-index.json',url.origin));
    if (replacementIndex.ok) {
      const replacement = (await replacementIndex.json())[key];
      if (replacement && allowed.includes(replacement)) {
        const next = new URL('/files/'+replacement.split('/').map(encodeURIComponent).join('/'),url.origin);
        next.search=url.search;
        return new Response(null,{status:302,headers:{location:next.href,'cache-control':'no-store'}});
      }
    }
    return new Response('This material has been replaced. Visit the VRX library.', {status:410});
  }

  const obj = request.method === 'HEAD'
    ? await env.FILES.head(key)
    : await env.FILES.get(key, { range: request.headers, onlyIf: request.headers });
  if (obj === null) return new Response('Not found', { status: 404 });

  const headers = new Headers();
  obj.writeHttpMetadata(headers);
  const ext = key.split('.').pop().toLowerCase();
  if (!headers.has('content-type')) headers.set('content-type', TYPES[ext] || 'application/octet-stream');
  headers.set('etag', obj.httpEtag);
  headers.set('accept-ranges', 'bytes');
  headers.set('x-object-size', String(obj.size));   // 文本类响应会被压缩、没有 content-length，归档核对用这个
  headers.set('cache-control', 'public, max-age=300, must-revalidate');
  headers.set('x-content-type-options', 'nosniff');
  const name = key.split('/').pop();
  const ascii = name.replace(/[^\x20-\x7e]/g, '_').replace(/"/g, '');
  const mode = url.searchParams.has('dl') ? 'attachment' : 'inline';
  headers.set('content-disposition', `${mode}; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(name)}`);

  if (request.method === 'HEAD') {
    headers.set('content-length', String(obj.size));
    return new Response(null, { headers });
  }
  // onlyIf 不满足时 R2 返回不带 body 的对象
  if (!('body' in obj)) return new Response(null, { status: 304, headers });

  if (obj.range && request.headers.has('range')) {
    const { offset = 0, length = obj.size - offset } = obj.range;
    headers.set('content-range', `bytes ${offset}-${offset + length - 1}/${obj.size}`);
    headers.set('content-length', String(length));
    return new Response(obj.body, { status: 206, headers });
  }
  headers.set('content-length', String(obj.size));
  return new Response(obj.body, { headers });
}
