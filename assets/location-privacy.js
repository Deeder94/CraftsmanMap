// MapLibre formerly stored zoom/lat/lng[/bearing/pitch] in the fragment.
export function stripLegacyMapHash(locationLike, historyLike) {
  const match = /^#-?\d+(?:\.\d+)?\/-?\d+(?:\.\d+)?\/-?\d+(?:\.\d+)?(?:\/-?\d+(?:\.\d+)?){0,2}$/.test(locationLike.hash || '');
  if (match) historyLike.replaceState(historyLike.state, '', locationLike.pathname + locationLike.search);
  return match;
}
