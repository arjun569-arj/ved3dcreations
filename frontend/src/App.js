import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import '@/App.css';
import Home from './pages/Home';
import Products from './pages/Products';
import ProductDetail from './pages/ProductDetail';
import Cart from './pages/Cart';
import Checkout from './pages/Checkout';
import Orders from './pages/Orders';
import Profile from './pages/Profile';
import Referral from './pages/Referral';
import Contact from './pages/Contact';
import LetterStudio from './pages/LetterStudio';
import Auth from './pages/Auth';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';
import Unsubscribe from './pages/Unsubscribe';
import AdminLogin from './pages/AdminLogin';
import AdminDashboard from './pages/AdminDashboard';
import AdminProducts from './pages/AdminProducts';
import AdminCategories from './pages/AdminCategories';
import AdminOrders from './pages/AdminOrders';
import AdminUsers from './pages/AdminUsers';
import AdminHero from './pages/AdminHero';
import AdminSettings from './pages/AdminSettings';
import AdminAnalytics from './pages/AdminAnalytics';
import AdminChat from './pages/AdminChat';
import AdminEncashment from './pages/AdminEncashment';
import AdminCoupons from './pages/AdminCoupons';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import ChatWidget from './components/ChatWidget';
import ScrollToTop from './components/ScrollToTop';
import RouteTracker from './components/RouteTracker';
import WhatsAppButton from './components/WhatsAppButton';
import { Toaster } from './components/ui/sonner';
import { ThemeProvider } from './components/ThemeProvider';
import { MotionConfig } from 'framer-motion';
import ScrollProgress from './components/effects/ScrollProgress';
import PageTransition from './components/effects/PageTransition';
import useSpotlight from './components/effects/useSpotlight';

import { useApp } from './context/AppContext';

function App() {
  const { user, setUser, cartCount, setCartCount, loading: isAuthChecking } = useApp();
  useSpotlight();

  const ProtectedRoute = ({ children, adminOnly = false }) => {
    // Show loading state while checking authentication
    if (isAuthChecking) {
      return (
        <div className="min-h-screen flex items-center justify-center">
          <div className="text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent mx-auto mb-4" />
            <p className="text-muted-foreground">Loading...</p>
          </div>
        </div>
      );
    }

    if (!user) {
      return <Navigate to="/login" />;
    }
    if (adminOnly && !user.is_admin) {
      return <Navigate to="/" />;
    }
    return children;
  };

  return (
    <ThemeProvider defaultTheme="dark">
      <MotionConfig reducedMotion="user">
      <div className="App min-h-screen bg-background text-foreground">
        <BrowserRouter>
          <ScrollToTop />
          <RouteTracker />
          <ScrollProgress />
          <Navbar />
          <PageTransition>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/products" element={<Products />} />
            <Route path="/products/:slug" element={<ProductDetail />} />
            <Route path="/contact" element={<Contact />} />
            <Route path="/letter-studio" element={<LetterStudio />} />
            <Route path="/cart" element={<ProtectedRoute><Cart /></ProtectedRoute>} />
            <Route path="/checkout" element={<ProtectedRoute><Checkout /></ProtectedRoute>} />
            <Route path="/orders" element={<ProtectedRoute><Orders /></ProtectedRoute>} />
            <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
            <Route path="/referral" element={<Referral />} />
            <Route path="/login" element={<Auth />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/unsubscribe" element={<Unsubscribe />} />
            <Route path="/admin/login" element={<AdminLogin />} />
            <Route path="/admin" element={<ProtectedRoute adminOnly><AdminDashboard /></ProtectedRoute>} />
            <Route path="/admin/products" element={<ProtectedRoute adminOnly><AdminProducts /></ProtectedRoute>} />
            <Route path="/admin/categories" element={<ProtectedRoute adminOnly><AdminCategories /></ProtectedRoute>} />
            <Route path="/admin/orders" element={<ProtectedRoute adminOnly><AdminOrders /></ProtectedRoute>} />
            <Route path="/admin/users" element={<ProtectedRoute adminOnly><AdminUsers /></ProtectedRoute>} />
            <Route path="/admin/hero" element={<ProtectedRoute adminOnly><AdminHero /></ProtectedRoute>} />
            <Route path="/admin/settings" element={<ProtectedRoute adminOnly><AdminSettings /></ProtectedRoute>} />
            <Route path="/admin/analytics" element={<ProtectedRoute adminOnly><AdminAnalytics /></ProtectedRoute>} />
            <Route path="/admin/chat" element={<ProtectedRoute adminOnly><AdminChat /></ProtectedRoute>} />
            <Route path="/admin/encashment" element={<ProtectedRoute adminOnly><AdminEncashment /></ProtectedRoute>} />
            <Route path="/admin/coupons" element={<ProtectedRoute adminOnly><AdminCoupons /></ProtectedRoute>} />
          </Routes>
          </PageTransition>
          <Footer />
          <ChatWidget />
          <WhatsAppButton />
          <Toaster position="top-right" />
        </BrowserRouter>
      </div>
      </MotionConfig>
    </ThemeProvider>
  );
}

export default App;
