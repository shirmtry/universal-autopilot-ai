import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  title: string;
  message: string;
  reloadLabel: string;
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Keep a local trace for debugging without sending data anywhere.
    console.error("Dashboard render error", error, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.error) {
      return (
        <div className="page">
          <div className="panel empty-state">
            <h2>{this.props.title}</h2>
            <p className="muted">{this.props.message}</p>
            <code className="mono small">{this.state.error.message}</code>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => window.location.reload()}>
              {this.props.reloadLabel}
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}