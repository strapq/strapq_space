import { forwardRef, useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

/** Password field with an eye button to show / hide what was typed. Accepts every <Input> prop. */
export const PasswordInput = forwardRef(function PasswordInput({ className, ...props }, ref) {
    const [visible, setVisible] = useState(false);
    return (
        <div className="relative">
            <Input ref={ref} {...props} type={visible ? 'text' : 'password'} className={cn('pr-10', className)} />
            <button
                type="button"
                onClick={() => setVisible((v) => !v)}
                className="absolute inset-y-0 right-0 flex items-center px-3 text-muted-foreground hover:text-foreground"
                aria-label={visible ? 'Hide password' : 'Show password'}
                title={visible ? 'Hide password' : 'Show password'}
                tabIndex={-1}
                data-testid={props['data-testid'] ? `${props['data-testid']}-toggle` : undefined}
            >
                {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
        </div>
    );
});

export default PasswordInput;
