import React, { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { cn } from '../../lib/utils';

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  /** `dashboard` is a wide, tall window over a strongly blurred page. */
  maxWidth?: 'sm' | 'md' | 'lg' | 'xl' | '2xl' | 'dashboard';
}

export const Modal: React.FC<ModalProps> = ({
  isOpen,
  onClose,
  title,
  subtitle,
  children,
  maxWidth = 'lg',
}) => {
  const titleId = useId();
  const subtitleId = useId();

  const dialogRef = useRef<HTMLDivElement>(null);
  const dashboard = maxWidth === 'dashboard';

  // Start the keyboard inside the dialog and hand it back on close.
  useEffect(() => {
    if (!isOpen) return;
    const before = document.activeElement as HTMLElement | null;
    if (!dialogRef.current?.contains(before)) dialogRef.current?.focus();
    return () => before?.focus?.();
  }, [isOpen]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    if (isOpen) {
      const previousOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      window.addEventListener('keydown', handleKeyDown);
      return () => {
        document.body.style.overflow = previousOverflow;
        window.removeEventListener('keydown', handleKeyDown);
      };
    }
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const maxWidthClasses = {
    sm: 'max-w-sm',
    md: 'max-w-md',
    lg: 'max-w-lg',
    xl: 'max-w-xl',
    '2xl': 'max-w-2xl',
    dashboard: 'max-w-7xl h-[92vh] max-h-[92vh] bg-slate-50',
  }[maxWidth];

  return createPortal(
    <div
      className={cn(
        'fixed inset-0 z-[100] flex items-center justify-center p-4 animate-fade-in',
        dashboard ? 'p-2 sm:p-4 bg-slate-900/40 backdrop-blur-md' : 'bg-slate-900/50 backdrop-blur-[2px]'
      )}
    >
      <div
        className="fixed inset-0"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={dialogRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={subtitle ? subtitleId : undefined}
        className={cn(
          'relative w-full outline-none bg-white border border-slate-200 rounded-lg shadow-xl overflow-hidden z-10 flex flex-col max-h-[90vh]',
          maxWidthClasses
        )}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 px-6 py-4 border-b border-slate-200 bg-slate-50/70 flex-shrink-0">
          <div className="min-w-0">
            <h3 id={titleId} className="text-sm font-semibold text-slate-900">
              {title}
            </h3>
            {subtitle && (
              <p id={subtitleId} className="text-xs text-slate-600 mt-1">
                {subtitle}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="text-slate-500 hover:text-slate-900 p-2 rounded-lg hover:bg-slate-200/70 transition-colors flex-shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Content */}
        <div
          className={cn(
            'overflow-y-auto text-xs text-slate-700',
            dashboard ? 'flex-1 min-h-0 p-3 sm:p-5' : 'p-6 space-y-4'
          )}
        >
          {children}
        </div>
      </div>
    </div>,
    document.body
  );
};
