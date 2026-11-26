// Bridge between the dashboard shell and the team-permissions module.
//
// The layout only needs `can(perm)` / `isOwner` to filter navigation for team
// members acting for a business, and a slot for the business switcher.
// Owners (not acting for anyone) can do everything.
export { usePermissions as usePermissionsSafe } from '@/hooks/usePermissions';
export { BusinessSwitcher as BusinessSwitcherSlot } from '@/components/BusinessSwitcher';
