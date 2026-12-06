export async function onRequest({ request, env }) {
  if (!env.API_ORIGIN) {
    return new Response("API_ORIGIN is not configured.", { status: 500 });
  }

  const incomingUrl = new URL(request.url);
  const apiOrigin = new URL(env.API_ORIGIN);
  incomingUrl.protocol = apiOrigin.protocol;
  incomingUrl.host = apiOrigin.host;

  const init = {
    method: request.method,
    headers: request.headers,
    redirect: request.redirect,
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
    init.duplex = "half";
  }

  return fetch(new Request(incomingUrl, init));
}
