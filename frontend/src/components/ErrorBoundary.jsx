import React from 'react'

export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, errorInfo) {
    console.error("ErrorBoundary caught an error:", error, errorInfo)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-rose-950 shadow-md">
          <h3 className="text-lg font-bold text-rose-800">Something went wrong</h3>
          <p className="mt-2 text-sm text-rose-900">An error occurred while rendering the chatbot.</p>
          {this.state.error && (
            <pre className="mt-4 overflow-auto rounded-xl bg-rose-950/10 p-3 text-xs font-mono text-rose-900 max-h-40">
              {this.state.error.toString()}
            </pre>
          )}
          <button
            onClick={() => this.setState({ hasError: false, error: null })}
            className="mt-4 rounded-xl bg-rose-800 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700 transition"
          >
            Try Again
          </button>
        </div>
      )
    }

    return this.props.children
  }
}
