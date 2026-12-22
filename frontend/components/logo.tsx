export function Logo({ className = "h-8 w-8" }: { className?: string }) {
  // Original mark: a lamp-shaped bowl with a steam swirl. Not derived from any existing brand.
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <circle cx="20" cy="20" r="19" fill="#f26b1d" />
      <path d="M9 21h22a11 11 0 0 1-22 0Z" fill="#fff8f0" />
      <path d="M17 17c-2-2.5 2-3.5 0-6.5M23 17c-2-2.5 2-3.5 0-6.5" stroke="#fff8f0" strokeWidth="2" strokeLinecap="round" fill="none" />
      <circle cx="20" cy="26" r="1.6" fill="#f26b1d" />
    </svg>
  );
}
