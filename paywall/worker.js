// Cloudflare Workers wrapper. Cloudflare already holds the whereyoustand.app domain;
// nothing there changes without Will's yes (Dec 9, 2026). The member check itself is
// host-neutral and lives in firebase/functions/core.js, so it can also run on Firebase.
import { handle, _test } from './firebase/functions/core.js';
export default { fetch: (req, env) => handle(req, env) };
export { _test };
