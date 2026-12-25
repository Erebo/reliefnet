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
    className="p-2.5 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700 flex items-start justify-between gap-2"
  >
    <div className="flex items-start gap-2 min-w-0">
      <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
      <span className="break-words leading-snug">{message}</span>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        disabled={disabled}
        className="flex-shrink-0 inline-flex items-center gap-1 px-2 py-1 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white rounded text-[10px] font-bold transition-colors"
      >
        <RefreshCw className="w-3 h-3" />
        {retryLabel}
      </button>
    )}
  </div>
);
