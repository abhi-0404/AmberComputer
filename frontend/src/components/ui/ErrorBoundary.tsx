import { AlertTriangle } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

/** If a screen crashes while drawing, show a friendly message instead of a blank page.
 *  (React requires a *class* component for this - it is the one place we use one.) */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Screen crashed:", error, info.componentStack);
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    // navigating to another page clears the error
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="mx-auto mt-10 max-w-lg rounded-xl border border-err/30 bg-err/5 p-6 text-center">
        <AlertTriangle className="mx-auto text-err" />
        <h2 className="mt-3 font-semibold">This screen ran into a problem</h2>
        <p className="mt-1 text-sm text-muted">Your jobs and data are safe - this only affected what's shown here.</p>
        <button onClick={() => location.reload()} className="mt-4 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-bg">
          Reload the page
        </button>
      </div>
    );
  }
}
