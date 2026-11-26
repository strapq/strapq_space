// <Can perm="orders:create">…</Can> — render children only if the current actor holds
// the permission (owners always do). `perm` may be a string or an array (all required);
// `any` takes an array where one match is enough. `fallback` renders otherwise.
import { usePermissions } from '@/hooks/usePermissions';

export function Can({ perm, any, fallback = null, children }) {
    const { can } = usePermissions();
    const all = perm ? (Array.isArray(perm) ? perm : [perm]) : [];
    const allowed = all.every((p) => can(p)) && (!any || any.length === 0 || any.some((p) => can(p)));
    return allowed ? children : fallback;
}

export default Can;

