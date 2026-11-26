// "Acting for" switcher: 'My account' + every business the user is a team member of.
// Renders nothing for users with no memberships. Switching reloads the dashboard so
// every page refetches with (or without) the X-Act-As header.
import { Building2, Check, ChevronsUpDown, User } from 'lucide-react';
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel,
    DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Button } from '@/components/ui/button';
import { usePermissions } from '@/hooks/usePermissions';

export function BusinessSwitcher({ className = '' }) {
    const { memberships, actingAs, current, setActingAs } = usePermissions();
    if (!memberships || memberships.length === 0) return null;

    const switchTo = (ownerId) => {
        if ((ownerId || null) === (actingAs || null)) return;
        setActingAs(ownerId);
        window.location.assign('/dashboard');
    };

    const label = current ? current.business_name : 'My account';

    return (
        <div className={`mt-2 ${className}`} data-testid="business-switcher">
            <DropdownMenu>
                <DropdownMenuTrigger asChild>
                    <Button variant="outline" size="sm" className="w-full justify-between rounded-sm h-auto py-1.5">
                        <span className="flex items-center gap-2 min-w-0">
                            {current ? <Building2 className="w-4 h-4 shrink-0" /> : <User className="w-4 h-4 shrink-0" />}
                            <span className="flex flex-col items-start min-w-0">
                                <span className="text-[10px] uppercase tracking-wide text-muted-foreground leading-none">
                                    Acting for
                                </span>
                                <span className="truncate text-sm max-w-[150px]">{label}</span>
                            </span>
                        </span>
                        <ChevronsUpDown className="w-4 h-4 opacity-60 shrink-0" />
                    </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start" className="w-64">
                    <DropdownMenuLabel className="text-xs text-muted-foreground">Switch account</DropdownMenuLabel>
                    <DropdownMenuItem onClick={() => switchTo(null)} data-testid="act-as-self">
                        <User className="w-4 h-4 mr-2" />
                        <span className="flex-1">My account</span>
                        {!actingAs && <Check className="w-4 h-4" />}
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    {memberships.map((m) => (
                        <DropdownMenuItem key={m.owner_id} onClick={() => switchTo(m.owner_id)}
                            data-testid={`act-as-${m.owner_id}`}>
                            <Building2 className="w-4 h-4 mr-2" />
                            <span className="flex-1 flex flex-col min-w-0">
                                <span className="truncate">{m.business_name}</span>
                                <span className="text-xs text-muted-foreground truncate">
                                    {m.role}{m.label ? ` · ${m.label}` : ''}
                                </span>
                            </span>
                            {actingAs === m.owner_id && <Check className="w-4 h-4" />}
                        </DropdownMenuItem>
                    ))}
                </DropdownMenuContent>
            </DropdownMenu>
        </div>
    );
}

export default BusinessSwitcher;

