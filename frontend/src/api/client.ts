import axios from 'axios';

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('reliefnet_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => {
    // A SPA host (or a misrouted rewrite) can answer an API call with the
    // app shell: 200 OK, `text/html`, body = index.html.  Axios swallows the
    // failed JSON.parse and hands back the raw string, which then blows up
    // later as `undefined.length` during render.  Fail here instead, so the
    // caller can show an error state rather than blank the page.
    const contentType = String(response.headers?.['content-type'] || '');
    if (contentType.includes('text/html')) {
      return Promise.reject(
        new Error(
          `API request to "${response.config?.url}" returned HTML instead of JSON. ` +
            'The API base URL is not reaching the backend — check VITE_API_BASE_URL ' +
            'and that /api is not being rewritten to the SPA shell.',
        ),
      );
    }
    return response;
  },
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('reliefnet_token');
      localStorage.removeItem('reliefnet_user');
    }

    // A 404 means the request reached a host that has no such route — the
    // API base URL is pointing somewhere the backend is not deployed.
    if (error.response?.status === 404) {
      const base = apiClient.defaults.baseURL;
      error.message =
        `No API route at "${base}" (404). The backend is not reachable at that ` +
        'address — set VITE_API_BASE_URL to the deployed backend URL.';
    }

    return Promise.reject(error);
  }
);
