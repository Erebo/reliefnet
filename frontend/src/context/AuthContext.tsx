import React, { createContext, useContext, useState, useEffect } from 'react';
import { User } from '../types';
import { apiClient } from '../api/client';

type LoginPromptStage = 'none' | 'popup' | 'notifs';

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string, user: User) => void;
  logout: () => void;
  isLoading: boolean;
  loginPromptStage: LoginPromptStage;
  advanceLoginPrompt: () => void;
  dismissLoginPrompt: () => void;
}

const NEW_REPORTS_PROMPT_KEY = 'reliefnet_new_reports_prompt';

function readStoredPromptStage(): LoginPromptStage {
  const value = sessionStorage.getItem(NEW_REPORTS_PROMPT_KEY);
  if (value === '1') return 'popup';
  if (value === '2') return 'notifs';
  return 'none';
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => {
    const saved = localStorage.getItem('reliefnet_user');
    return saved ? JSON.parse(saved) : null;
  });
  const [token, setToken] = useState<string | null>(() => {
    return localStorage.getItem('reliefnet_token');
  });
  const [isLoading, setIsLoading] = useState(true);
  const [loginPromptStage, setLoginPromptStage] = useState<LoginPromptStage>(readStoredPromptStage);

  useEffect(() => {
    const fetchMe = async () => {
      if (token) {
        if (import.meta.env.DEV && token.startsWith('demo-')) {
          setIsLoading(false);
          return;
        }
        try {
          const res = await apiClient.get<User>('/auth/me');
          setUser(res.data);
          localStorage.setItem('reliefnet_user', JSON.stringify(res.data));
        } catch {
          logout();
        }
      }
      setIsLoading(false);
    };
    fetchMe();
  }, [token]);

  const login = (newToken: string, newUser: User) => {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem('reliefnet_token', newToken);
    localStorage.setItem('reliefnet_user', JSON.stringify(newUser));
    sessionStorage.setItem(NEW_REPORTS_PROMPT_KEY, '1');
    setLoginPromptStage('popup');
  };

  const advanceLoginPrompt = () => {
    sessionStorage.setItem(NEW_REPORTS_PROMPT_KEY, '2');
    setLoginPromptStage('notifs');
  };

  const dismissLoginPrompt = () => {
    sessionStorage.removeItem(NEW_REPORTS_PROMPT_KEY);
    setLoginPromptStage('none');
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('reliefnet_token');
    localStorage.removeItem('reliefnet_user');
    sessionStorage.removeItem(NEW_REPORTS_PROMPT_KEY);
    setLoginPromptStage('none');
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        login,
        logout,
        isLoading,
        loginPromptStage,
        advanceLoginPrompt,
        dismissLoginPrompt,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
