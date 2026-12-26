/** Sidebar modules. Add a product module here (with its sub-pages) and give it routes in AppShell. */
export const MODULES = [
  {
    path: '/deps',
    label: 'Chaukas Deps',
    icon: '⛨',
    children: [
      { path: '/deps', label: 'Overview' },
      { path: '/deps/tokens', label: 'Tokens' },
      { path: '/deps/github', label: 'GitHub' },
      { path: '/deps/repositories', label: 'Repositories & scans' },
    ],
  },
]
