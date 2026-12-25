import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface InlineErrorAlertProps {
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  disabled?: boolean;
}

/**
 * Displays an explicit API failure message with an optional retry action
 * so mutations never silently pretend to succeed.
 */
export const InlineErrorAlert: React.FC<InlineErrorAlertProps> = ({
  message,
  onRetry,
  retryLabel = 'Retry',
  disabled = false,
}) => (
  <div
    role="alert"
    className="p-4 bg-red-50 border border-red-200 rounded-lg text-xs text-red-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
  >
    <div className="flex items-start gap-2.5 min-w-0">
      <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" aria-hidden="true" />
      <span className="break-words leading-relaxed font-medium">{message}</span>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        disabled={disabled}
        className="flex-shrink-0 inline-flex items-center justify-center gap-1.5 px-3 py-2 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition-colors"
      >
        <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
        <span>{retryLabel}</span>
      </button>
    )}
  </div>
);
