import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface Props {
  children: React.ReactNode;
  /** Optional label shown in the fallback, e.g. "Intelligence dashboard". */
  label?: string;
}

interface State {
  error: Error | null;
}

/**
 * Catches render-time exceptions so one broken panel shows a readable error
 * instead of unmounting the whole app to a blank white page.
 */
export class ErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(prevProps: Props) {
    // Reset the boundary when the route/content changes so a transient
    // failure does not stick until a full page reload.
    if (this.state.error && prevProps.children !== this.props.children) {
      this.setState({ error: null });
    }
  }

  handleReset = () => {
    this.setState({ error: null });
  };

  render() {
    const { error } = this.state;
    if (!error) {
      return this.props.children;
    }

    return (
      <div className="bg-white border border-red-200 rounded-lg p-6 shadow-sm">
        <div className="flex items-start gap-3">
          <span className="flex-shrink-0 w-8 h-8 rounded-lg bg-red-50 border border-red-200 flex items-center justify-center">
            <AlertTriangle className="w-4 h-4 text-red-600" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-sm font-semibold text-slate-900">
              {this.props.label ? `${this.props.label} could not be displayed` : 'Something went wrong'}
            </h2>
            <p className="text-xs text-slate-600 mt-1">
              The rest of the workspace remains usable. Retry, or verify the backend API connection.
            </p>
            <pre className="mt-3 text-xs font-mono text-red-800 bg-red-50 border border-red-200 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap break-words">
              {error.message || String(error)}
            </pre>
            <button
              type="button"
              onClick={this.handleReset}
              className="mt-4 inline-flex items-center gap-1.5 px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-semibold transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          </div>
        </div>
      </div>
    );
  }
}
