import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShoppingCart, User, LogOut, LayoutDashboard } from 'lucide-react';
import { Button } from './ui/button';
import { toast } from 'sonner';
import { ThemeToggle } from './ThemeToggle';

export default function Navbar({ user, setUser, cartCount }) {
  const navigate = useNavigate();

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
    toast.success('Logged out successfully');
    navigate('/');
  };

  return (
    <nav className="fixed top-0 left-0 right-0 z-50 glass-morphic border-b border-white/5" data-testid="main-navbar">
      <div className="max-w-7xl mx-auto px-6 py-4">
        <div className="flex items-center justify-between">
          <Link to="/" className="flex items-center gap-3" data-testid="logo-link">
            <img 
              src="https://customer-assets.emergentagent.com/job_threedy-market-7/artifacts/urt0p1iq_file_00000000b95471fda339a02d2c655452.png" 
              alt="Ved3dCreations" 
              className="h-12 w-auto"
            />
            <span className="text-2xl font-bold tracking-tight text-foreground">Ved3dCreations</span>
          </Link>

          <div className="flex items-center gap-4">
            <ThemeToggle />
            
            <Link to="/products" data-testid="products-link">
              <Button variant="ghost" className="text-foreground hover:text-primary transition-colors duration-300">
                Products
              </Button>
            </Link>

            <Link to="/contact" data-testid="contact-link">
              <Button variant="ghost" className="text-foreground hover:text-primary transition-colors duration-300">
                Contact
              </Button>
            </Link>

            {user ? (
              <>
                {user.is_admin ? (
                  <Link to="/admin" data-testid="admin-dashboard-link">
                    <Button variant="ghost" className="text-foreground hover:text-primary transition-colors duration-300">
                      <LayoutDashboard className="h-5 w-5 mr-2" />
                      Dashboard
                    </Button>
                  </Link>
                ) : (
                  <>
                    <Link to="/cart" data-testid="cart-link">
                      <Button variant="ghost" className="relative text-foreground hover:text-primary transition-colors duration-300">
                        <ShoppingCart className="h-5 w-5" />
                        {cartCount > 0 && (
                          <span className="absolute -top-1 -right-1 bg-secondary text-white text-xs rounded-full h-5 w-5 flex items-center justify-center" data-testid="cart-count">
                            {cartCount}
                          </span>
                        )}
                      </Button>
                    </Link>
                    <Link to="/orders" data-testid="orders-link">
                      <Button variant="ghost" className="text-foreground hover:text-primary transition-colors duration-300">
                        Orders
                      </Button>
                    </Link>
                    <Link to="/profile" data-testid="profile-link">
                      <Button variant="ghost" className="text-foreground hover:text-primary transition-colors duration-300">
                        Profile
                      </Button>
                    </Link>
                  </>
                )}
                <Button 
                  variant="ghost" 
                  onClick={handleLogout}
                  className="text-foreground hover:text-destructive transition-colors duration-300"
                  data-testid="logout-button"
                >
                  <LogOut className="h-5 w-5 mr-2" />
                  Logout
                </Button>
              </>
            ) : (
              <Link to="/login" data-testid="login-link">
                <Button className="rounded-full bg-primary hover:bg-primary/90 text-white px-6 shadow-[0_0_20px_rgba(139,92,246,0.3)] hover:shadow-[0_0_30px_rgba(139,92,246,0.5)] hover:-translate-y-1 transition-all duration-300">
                  <User className="h-5 w-5 mr-2" />
                  Login
                </Button>
              </Link>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
}
