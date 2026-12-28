try {
  const theme = localStorage.getItem('unleak.theme')
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme
} catch { /* Use the system theme. */ }
