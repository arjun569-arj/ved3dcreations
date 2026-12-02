import React, { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Tag, Plus, Trash2, Pencil, Link2, Percent, IndianRupee } from 'lucide-react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '../components/ui/dialog';
import PageLoadingState from '../components/PageLoadingState';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SHOP = 'https://www.ved3dcreations.com';
const auth = () => ({ headers: { Authorization: `Bearer ${sessionStorage.getItem('token')}` } });

const EMPTY = {
  code: '', description: '', kind: 'percent', value: 10, min_order: 0, max_discount: '',
  first_order_only: false, per_user_limit: 1, usage_limit: '', expires_at: '', active: true,
};

const summary = (c) =>
  c.kind === 'percent'
    ? `${c.value}% off${c.max_discount ? ` (up to ₹${c.max_discount})` : ''}`
    : `₹${c.value} off`;

export default function AdminCoupons() {
  const [coupons, setCoupons] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(EMPTY);
  const [editingId, setEditingId] = useState(null);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setCoupons((await axios.get(`${API}/admin/coupons`, auth())).data);
    } catch {
      toast.error('Could not load coupons');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const startNew = () => { setForm(EMPTY); setEditingId(null); setOpen(true); };
  const startEdit = (c) => {
    setForm({ ...EMPTY, ...c, max_discount: c.max_discount ?? '', usage_limit: c.usage_limit ?? '', expires_at: (c.expires_at || '').slice(0, 10) });
    setEditingId(c.id);
    setOpen(true);
  };

  const payload = (f) => ({
    code: f.code.trim().toUpperCase(),
    description: f.description.trim(),
    kind: f.kind,
    value: Number(f.value),
    min_order: Number(f.min_order) || 0,
    max_discount: f.kind === 'percent' && f.max_discount !== '' ? Number(f.max_discount) : null,
    first_order_only: !!f.first_order_only,
    per_user_limit: Number(f.per_user_limit) || 1,
    usage_limit: f.usage_limit !== '' ? Number(f.usage_limit) : null,
    expires_at: f.expires_at || null,
    active: !!f.active,
  });

  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editingId) await axios.put(`${API}/admin/coupons/${editingId}`, payload(form), auth());
      else await axios.post(`${API}/admin/coupons`, payload(form), auth());
      toast.success(editingId ? 'Coupon updated' : 'Coupon created');
      setOpen(false);
      load();
    } catch (error) {
      toast.error(typeof error.response?.data?.detail === 'string' ? error.response.data.detail : 'Could not save coupon');
    } finally {
      setSaving(false);
    }
  };

  const toggle = async (c) => {
    try {
      await axios.put(`${API}/admin/coupons/${c.id}`, payload({ ...c, max_discount: c.max_discount ?? '', usage_limit: c.usage_limit ?? '', expires_at: c.expires_at || '', active: !c.active }), auth());
      load();
    } catch {
      toast.error('Could not update coupon');
    }
  };

  const remove = async (c) => {
    if (!window.confirm(`Delete coupon ${c.code}? Customers will no longer be able to use it.`)) return;
    try {
      await axios.delete(`${API}/admin/coupons/${c.id}`, auth());
      toast.success('Coupon deleted');
      load();
    } catch {
      toast.error('Could not delete coupon');
    }
  };

  const copyLink = async (c) => {
    const link = `${SHOP}/?coupon=${encodeURIComponent(c.code)}`;
    try {
      await navigator.clipboard.writeText(link);
      toast.success('Promo link copied — it applies the code automatically at checkout');
    } catch {
      window.prompt('Copy this promo link:', link);
    }
  };

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));

  if (loading) return <PageLoadingState title="Loading coupons" />;

  return (
    <div className="min-h-screen pt-32 px-6 md:px-12 pb-20" data-testid="admin-coupons-page">
      <div className="max-w-6xl mx-auto">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-10">
          <div>
            <h1 className="text-4xl md:text-5xl font-semibold tracking-tight mb-2">Coupons</h1>
            <p className="text-muted-foreground">Discount codes for offers, festivals and influencers. Share a promo link to apply a code automatically.</p>
          </div>
          <Button onClick={startNew} className="rounded-full" data-testid="new-coupon">
            <Plus className="h-4 w-4 mr-2" /> New coupon
          </Button>
        </div>

        {coupons.length === 0 ? (
          <div className="glass-morphic rounded-2xl p-10 text-center">
            <Tag className="h-10 w-10 mx-auto mb-4 text-primary" />
            <p className="text-lg font-medium mb-1">No coupons yet</p>
            <p className="text-sm text-muted-foreground mb-6">Start with a welcome offer, e.g. <b>WELCOME10</b>: 10% off, first order only, up to ₹200.</p>
            <Button onClick={startNew} className="rounded-full">Create your first coupon</Button>
          </div>
        ) : (
          <div className="grid gap-4">
            {coupons.map((c, i) => (
              <motion.div
                key={c.id}
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.04 }}
                className={`glass-morphic rounded-2xl p-5 flex flex-wrap items-center gap-4 ${c.active ? '' : 'opacity-60'}`}
                data-testid={`coupon-${c.code}`}
              >
                <div className="h-12 w-12 rounded-xl bg-primary/15 text-primary flex items-center justify-center shrink-0">
                  {c.kind === 'percent' ? <Percent className="h-5 w-5" /> : <IndianRupee className="h-5 w-5" />}
                </div>
                <div className="flex-1 min-w-[220px]">
                  <p className="font-mono text-lg font-bold tracking-wider">{c.code} {!c.active && <span className="ml-2 text-xs font-sans font-medium text-muted-foreground">(off)</span>}</p>
                  <p className="text-sm text-muted-foreground">
                    {summary(c)}
                    {c.min_order > 0 && ` · min order ₹${c.min_order}`}
                    {c.first_order_only && ' · first order only'}
                    {` · ${c.per_user_limit}× per customer`}
                    {c.expires_at && ` · until ${c.expires_at.slice(0, 10)}`}
                  </p>
                  {c.description && <p className="text-xs text-muted-foreground mt-0.5">{c.description}</p>}
                </div>
                <div className="text-sm text-right min-w-[90px]">
                  <p className="font-semibold">{c.used_count || 0}{c.usage_limit ? ` / ${c.usage_limit}` : ''}</p>
                  <p className="text-xs text-muted-foreground">used</p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" className="rounded-full" onClick={() => copyLink(c)} title="Copy promo link"><Link2 className="h-4 w-4" /></Button>
                  <Button size="sm" variant="outline" className="rounded-full" onClick={() => toggle(c)}>{c.active ? 'Turn off' : 'Turn on'}</Button>
                  <Button size="sm" variant="outline" className="rounded-full" onClick={() => startEdit(c)} title="Edit"><Pencil className="h-4 w-4" /></Button>
                  <Button size="sm" variant="outline" className="rounded-full hover:text-destructive" onClick={() => remove(c)} title="Delete"><Trash2 className="h-4 w-4" /></Button>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editingId ? 'Edit coupon' : 'New coupon'}</DialogTitle>
            <DialogDescription>Discounts apply to products, not shipping. Leave a limit blank for no limit.</DialogDescription>
          </DialogHeader>
          <form onSubmit={save} className="grid gap-4" data-testid="coupon-form">
            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2 sm:col-span-1">
                <Label htmlFor="c-code">Code</Label>
                <Input id="c-code" value={form.code} onChange={(e) => setForm((f) => ({ ...f, code: e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g, '') }))} placeholder="WELCOME10" required minLength={3} maxLength={32} className="font-mono uppercase" />
              </div>
              <div className="col-span-2 sm:col-span-1">
                <Label htmlFor="c-kind">Type</Label>
                <select id="c-kind" value={form.kind} onChange={set('kind')} className="w-full h-10 rounded-md border border-input bg-background px-3 text-sm">
                  <option value="percent">Percentage off</option>
                  <option value="flat">Flat ₹ off</option>
                </select>
              </div>
              <div>
                <Label htmlFor="c-value">{form.kind === 'percent' ? 'Percent off' : 'Amount off (₹)'}</Label>
                <Input id="c-value" type="number" min="1" max={form.kind === 'percent' ? 90 : undefined} step="any" value={form.value} onChange={set('value')} required />
              </div>
              {form.kind === 'percent' ? (
                <div>
                  <Label htmlFor="c-max">Max discount (₹)</Label>
                  <Input id="c-max" type="number" min="1" step="any" value={form.max_discount} onChange={set('max_discount')} placeholder="No cap" />
                </div>
              ) : <div />}
              <div>
                <Label htmlFor="c-min">Minimum order (₹)</Label>
                <Input id="c-min" type="number" min="0" step="any" value={form.min_order} onChange={set('min_order')} />
              </div>
              <div>
                <Label htmlFor="c-exp">Expires on</Label>
                <Input id="c-exp" type="date" value={form.expires_at} onChange={set('expires_at')} />
              </div>
              <div>
                <Label htmlFor="c-per">Uses per customer</Label>
                <Input id="c-per" type="number" min="1" max="100" value={form.per_user_limit} onChange={set('per_user_limit')} required />
              </div>
              <div>
                <Label htmlFor="c-total">Total uses</Label>
                <Input id="c-total" type="number" min="1" value={form.usage_limit} onChange={set('usage_limit')} placeholder="Unlimited" />
              </div>
              <div className="col-span-2">
                <Label htmlFor="c-desc">Shown to customers (optional)</Label>
                <Input id="c-desc" value={form.description} onChange={set('description')} maxLength={200} placeholder="Welcome offer: 10% off your first order" />
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.first_order_only} onChange={set('first_order_only')} /> First order only</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.active} onChange={set('active')} /> Active</label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save coupon'}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
