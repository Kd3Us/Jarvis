// What is for us (support, technical demo), not for the user, is on the screen only with ?debug=1 in the address: the
// « Technical details » (D20), and how long an answer took in a live conversation (D67). Without it nothing is rendered: no
// block, no empty space, no mention.
export function debugMode(): boolean {
  return new URLSearchParams(window.location.search).get('debug') === '1'
}
