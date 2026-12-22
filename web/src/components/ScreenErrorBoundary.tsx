import { Component, type ComponentChildren } from "preact";

interface ScreenErrorBoundaryProps {
  screenLabel: string;
  children: ComponentChildren;
}

interface ScreenErrorBoundaryState {
  hasError: boolean;
  errorMessage: string;
}

export class ScreenErrorBoundary extends Component<
  ScreenErrorBoundaryProps,
  ScreenErrorBoundaryState
> {
  override state: ScreenErrorBoundaryState = {
    hasError: false,
    errorMessage: "",
  };

  static override getDerivedStateFromError(error: unknown): ScreenErrorBoundaryState {
    const msg = error instanceof Error ? error.message : String(error);
    return {
      hasError: true,
      errorMessage: msg.slice(0, 240),
    };
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, errorMessage: "" });
  };

  override render() {
    if (this.state.hasError) {
      return (
        <section
          class="card"
          role="alert"
          data-testid="screen-error-boundary-fallback"
          style={{
            borderColor: "#f59e0b",
            background: "rgba(245, 158, 11, 0.08)",
            padding: "1.25rem",
          }}
        >
          <h3 style={{ marginTop: 0 }}>
            {this.props.screenLabel} encountered a display issue
          </h3>
          <p class="muted" style={{ marginBottom: "0.75rem" }}>
            Your session and saved data are safe. You can reload this view or switch to
            another tab while we keep working.
          </p>
          {this.state.errorMessage ? (
            <p class="muted" style={{ fontSize: "0.82rem", fontFamily: "monospace" }}>
              Detail: {this.state.errorMessage}
            </p>
          ) : null}
          <button type="button" class="btn-secondary" onClick={this.handleReset}>
            Reload {this.props.screenLabel}
          </button>
        </section>
      );
    }
    return this.props.children;
  }
}
