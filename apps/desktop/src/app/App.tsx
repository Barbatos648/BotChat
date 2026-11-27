import { RouterProvider } from 'react-router-dom';

import { router } from './router';

/** 应用根组件：仅负责装配，不写业务逻辑。 */
export function App() {
  return <RouterProvider router={router} />;
}
