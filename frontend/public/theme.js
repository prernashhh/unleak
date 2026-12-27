try {
  const theme = localStorage.getItem('sieve.theme')
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme
} catch { /* Use the system theme. */ }
