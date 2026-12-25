import React from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Navbar } from './Navbar';

export const AppLayout: React.FC = () => {
  const location = useLocation();
  const isMap = location.pathname === '/map';

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans text-slate-900 antialiased selection:bg-slate-200 selection:text-slate-900">
      <Navbar />
      <main
        className={`flex-1 flex flex-col ${
          isMap
            ? 'h-[calc(100vh-4rem)] overflow-hidden'
            : 'overflow-y-auto px-4 py-4 md:p-6 max-w-7xl w-full mx-auto'
        }`}
      >
        <Outlet />
      </main>
    </div>
  );
};
