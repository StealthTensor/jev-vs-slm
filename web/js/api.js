async function read(response) {
  const payload = await response.json().catch(() => ({ error: `The server answered ${response.status}.` }));
  if (!response.ok) throw new Error(payload.error ?? `The server answered ${response.status}.`);
  return payload;
}

export const get = async (path) => read(await fetch(`/api/${path}`));

export const post = async (path, body, signal) =>
  read(await fetch(`/api/${path}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), signal,
  }));
