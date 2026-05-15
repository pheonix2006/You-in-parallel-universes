import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ErrorDisplay from './ErrorDisplay';

describe('ErrorDisplay', () => {
  it('displays the error message', () => {
    render(<ErrorDisplay message="Network connection failed" />);
    expect(screen.getByText('Network connection failed')).toBeInTheDocument();
  });

  it('shows retry button with default text when onRetry is provided', () => {
    render(<ErrorDisplay message="Something went wrong" onRetry={() => {}} />);
    const button = screen.getByRole('button', { name: 'Retry' });
    expect(button).toBeInTheDocument();
  });

  it('hides retry button when onRetry is not provided', () => {
    render(<ErrorDisplay message="Something went wrong" />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('calls onRetry when retry button is clicked', async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorDisplay message="Something went wrong" onRetry={onRetry} />);
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
