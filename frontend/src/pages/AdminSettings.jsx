import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { CreditCard, Save, Megaphone } from 'lucide-react';
import { Button } from '../components/ui/button';
import { Label } from '../components/ui/label';
import { Input } from '../components/ui/input';
import { Switch } from '../components/ui/switch';
import { toast } from 'sonner';
import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export default function AdminSettings() {
  const [settings, setSettings] = useState({ 
    razorpay_enabled: true,
    announcement_message: '',
    announcement_enabled: false
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    const token = localStorage.getItem('token');
    try {
      const response = await axios.get(`${API}/admin/settings`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setSettings(response.data);
    } catch (error) {
      console.error('Failed to fetch settings:', error);
      toast.error('Failed to load settings');
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    const token = localStorage.getItem('token');
    setSaving(true);
    try {
      await axios.put(`${API}/admin/settings`, settings, {
        headers: { Authorization: `Bearer ${token}` }
      });
      toast.success('Settings updated successfully');
    } catch (error) {
      console.error('Failed to update settings:', error);
      toast.error('Failed to update settings');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="min-h-screen pt-32 px-6 md:px-12 pb-20">
      <div className="max-w-4xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center justify-between mb-12">
            <div>
              <h1 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4">Settings</h1>
              <p className="text-base md:text-lg text-muted-foreground">Configure store-wide options</p>
            </div>
            <Button 
              onClick={handleSave} 
              disabled={saving}
              className="rounded-full px-8 py-6 bg-primary hover:bg-primary/90 text-white shadow-[0_0_20px_rgba(139,92,246,0.3)] hover:shadow-[0_0_30px_rgba(139,92,246,0.5)] transition-all duration-300"
            >
              {saving ? 'Saving...' : (
                <span className="flex items-center gap-2">
                  <Save className="h-5 w-5" />
                  Save Changes
                </span>
              )}
            </Button>
          </div>

          <div className="space-y-6">
            <div className="glass-morphic rounded-2xl p-8 border border-white/10">
              <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-4">
                  <div className="h-12 w-12 rounded-2xl bg-primary/10 flex items-center justify-center">
                    <Megaphone className="h-6 w-6 text-primary" />
                  </div>
                  <div>
                    <h3 className="text-xl font-semibold mb-1">Announcement Bar</h3>
                    <p className="text-muted-foreground">Display a running message on the homepage for offers or updates</p>
                  </div>
                </div>
                <Switch 
                  checked={settings.announcement_enabled}
                  onCheckedChange={(checked) => setSettings({ ...settings, announcement_enabled: checked })}
                  className="data-[state=checked]:bg-primary"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="announcement_message">Announcement Message</Label>
                <Input 
                  id="announcement_message"
                  placeholder="e.g. Free shipping on orders over ₹999! 🎉"
                  value={settings.announcement_message}
                  onChange={(e) => setSettings({ ...settings, announcement_message: e.target.value })}
                  className="bg-white/5 border-white/10 focus:border-primary/50"
                />
              </div>
            </div>

            <div className="glass-morphic rounded-2xl p-8 border border-white/10">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                  <div className="h-12 w-12 rounded-2xl bg-primary/10 flex items-center justify-center">
                    <CreditCard className="h-6 w-6 text-primary" />
                  </div>
                  <div>
                    <h3 className="text-xl font-semibold mb-1">Razorpay Payments</h3>
                    <p className="text-muted-foreground">Allow customers to pay using Razorpay (UPI, Cards, Netbanking)</p>
                  </div>
                </div>
                <Switch 
                  checked={settings.razorpay_enabled}
                  onCheckedChange={(checked) => setSettings({ ...settings, razorpay_enabled: checked })}
                  className="data-[state=checked]:bg-primary"
                />
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
