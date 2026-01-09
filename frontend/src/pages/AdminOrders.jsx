import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { ShoppingBag, Calendar, CreditCard, User, MapPin, Truck } from 'lucide-react';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Button } from '../components/ui/button';
import { toast } from 'sonner';
import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export default function AdminOrders() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [trackingInfo, setTrackingInfo] = useState({});

  useEffect(() => {
    fetchOrders();
  }, []);

  const fetchOrders = async () => {
    const token = localStorage.getItem('token');
    try {
      const response = await axios.get(`${API}/admin/orders`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setOrders(response.data);
      
      // Initialize tracking info state
      const initialTracking = {};
      response.data.forEach(order => {
        initialTracking[order.id] = {
          tracking_number: order.tracking_number || '',
          courier_service: order.courier_service || ''
        };
      });
      setTrackingInfo(initialTracking);
    } catch (error) {
      toast.error('Failed to fetch orders');
    } finally {
      setLoading(false);
    }
  };

  const handleStatusUpdate = async (orderId, newStatus) => {
    const token = localStorage.getItem('token');
    const updateData = { order_status: newStatus };
    
    // Include tracking info if status is shipped or delivered
    if ((newStatus === 'shipped' || newStatus === 'delivered') && trackingInfo[orderId]) {
      if (trackingInfo[orderId].tracking_number) {
        updateData.tracking_number = trackingInfo[orderId].tracking_number;
      }
      if (trackingInfo[orderId].courier_service) {
        updateData.courier_service = trackingInfo[orderId].courier_service;
      }
    }
    
    try {
      await axios.put(
        `${API}/admin/orders/${orderId}/status`,
        updateData,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      toast.success('Order status updated successfully');
      fetchOrders();
    } catch (error) {
      toast.error('Failed to update order status');
    }
  };

  const updateTrackingInfo = (orderId, field, value) => {
    setTrackingInfo(prev => ({
      ...prev,
      [orderId]: {
        ...prev[orderId],
        [field]: value
      }
    }));
  };

  const saveTrackingInfo = async (orderId) => {
    const token = localStorage.getItem('token');
    try {
      await axios.put(
        `${API}/admin/orders/${orderId}/status`,
        {
          order_status: orders.find(o => o.id === orderId)?.order_status,
          ...trackingInfo[orderId]
        },
        { headers: { Authorization: `Bearer ${token}` } }
      );
      toast.success('Tracking information updated');
      fetchOrders();
    } catch (error) {
      toast.error('Failed to update tracking information');
    }
  };

  const getStatusColor = (status) => {
    const colors = {
      placed: 'bg-blue-500/10 text-blue-500',
      confirmed: 'bg-green-500/10 text-green-500',
      packed: 'bg-yellow-500/10 text-yellow-500',
      shipped: 'bg-purple-500/10 text-purple-500',
      delivered: 'bg-accent/10 text-accent',
      cancelled: 'bg-destructive/10 text-destructive'
    };
    return colors[status] || 'bg-primary/10 text-primary';
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center pt-20" data-testid="loading">
        <div className="text-center">
          <ShoppingBag className="h-16 w-16 mx-auto mb-4 text-primary animate-pulse" />
          <p className="text-muted-foreground">Loading orders...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen pt-32 px-6 md:px-12 pb-20" data-testid="admin-orders-page">
      <div className="max-w-7xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <h1 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4" data-testid="orders-title">All Orders</h1>
          <p className="text-muted-foreground mb-12">Manage customer orders</p>

          {orders.length > 0 ? (
            <div className="space-y-6">
              {orders.map((order, index) => (
                <motion.div
                  key={order.id}
                  initial={{ opacity: 0, y: 30 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: index * 0.1 }}
                  className="glass-morphic rounded-2xl p-6"
                  data-testid={`order-${order.id}`}
                >
                  <div className="grid md:grid-cols-3 gap-6">
                    <div className="space-y-4">
                      <div className="flex items-center gap-3">
                        <ShoppingBag className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Order ID</p>
                          <p className="font-mono text-sm" data-testid={`order-id-${order.id}`}>{order.id.slice(0, 12).toUpperCase()}</p>
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <User className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Customer</p>
                          <p className="text-sm" data-testid={`customer-name-${order.id}`}>{order.shipping_address.fullName}</p>
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <Calendar className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Order Date</p>
                          <p className="text-sm" data-testid={`order-date-${order.id}`}>
                            {new Date(order.created_at).toLocaleDateString('en-IN', {
                              year: 'numeric',
                              month: 'short',
                              day: 'numeric'
                            })}
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="space-y-4">
                      <div className="flex items-center gap-3">
                        <CreditCard className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Payment</p>
                          <p className="text-sm capitalize" data-testid={`payment-method-${order.id}`}>
                            {order.payment_method === 'cod' ? 'Cash on Delivery' : 'Online'}
                          </p>
                        </div>
                      </div>

                      <div>
                        <p className="text-sm text-muted-foreground mb-2">Order Status</p>
                        <Select 
                          value={order.order_status} 
                          onValueChange={(value) => handleStatusUpdate(order.id, value)}
                        >
                          <SelectTrigger className={`w-full ${getStatusColor(order.order_status)}`} data-testid={`order-status-select-${order.id}`}>
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="placed">Placed</SelectItem>
                            <SelectItem value="confirmed">Confirmed</SelectItem>
                            <SelectItem value="packed">Packed</SelectItem>
                            <SelectItem value="shipped">Shipped</SelectItem>
                            <SelectItem value="delivered">Delivered</SelectItem>
                            <SelectItem value="cancelled">Cancelled</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>

                      {(order.order_status === 'shipped' || order.order_status === 'delivered') && (
                        <div className="space-y-3 pt-3 border-t border-white/10">
                          <div className="flex items-center gap-2 text-primary">
                            <Truck className="h-4 w-4" />
                            <p className="text-sm font-semibold">Tracking Information</p>
                          </div>
                          
                          <div className="space-y-2">
                            <Label htmlFor={`courier-${order.id}`} className="text-xs">Courier Service</Label>
                            <Select 
                              value={trackingInfo[order.id]?.courier_service || ''} 
                              onValueChange={(value) => updateTrackingInfo(order.id, 'courier_service', value)}
                            >
                              <SelectTrigger className="bg-white/5 border-white/10 h-9" data-testid={`courier-select-${order.id}`}>
                                <SelectValue placeholder="Select courier" />
                              </SelectTrigger>
                              <SelectContent>
                                <SelectItem value="bluedart">Blue Dart</SelectItem>
                                <SelectItem value="delhivery">Delhivery</SelectItem>
                                <SelectItem value="dtdc">DTDC</SelectItem>
                                <SelectItem value="ecom">Ecom Express</SelectItem>
                                <SelectItem value="fedex">FedEx</SelectItem>
                                <SelectItem value="indiapost">India Post</SelectItem>
                                <SelectItem value="professional">Professional Couriers</SelectItem>
                                <SelectItem value="shadowfax">Shadowfax</SelectItem>
                                <SelectItem value="xpressbees">Xpressbees</SelectItem>
                              </SelectContent>
                            </Select>
                          </div>

                          <div className="space-y-2">
                            <Label htmlFor={`tracking-${order.id}`} className="text-xs">Tracking Number</Label>
                            <Input
                              id={`tracking-${order.id}`}
                              value={trackingInfo[order.id]?.tracking_number || ''}
                              onChange={(e) => updateTrackingInfo(order.id, 'tracking_number', e.target.value)}
                              placeholder="Enter tracking number"
                              className="bg-white/5 border-white/10 h-9"
                              data-testid={`tracking-input-${order.id}`}
                            />
                          </div>

                          <Button
                            onClick={() => saveTrackingInfo(order.id)}
                            size="sm"
                            className="w-full rounded-full bg-primary hover:bg-primary/90 mt-2"
                            data-testid={`save-tracking-${order.id}`}
                          >
                            Save Tracking Info
                          </Button>
                        </div>
                      )}

                      <div>
                        <p className="text-sm text-muted-foreground mb-2">Payment Status</p>
                        <span className={`inline-flex px-3 py-1 rounded-full font-semibold text-sm ${
                          order.payment_status === 'paid' 
                            ? 'bg-accent/10 text-accent' 
                            : 'bg-yellow-500/10 text-yellow-500'
                        }`} data-testid={`payment-status-${order.id}`}>
                          {order.payment_status.toUpperCase()}
                        </span>
                      </div>
                    </div>

                    <div className="space-y-4">
                      <div className="flex items-start gap-3">
                        <MapPin className="h-5 w-5 text-primary mt-1" />
                        <div>
                          <p className="text-sm text-muted-foreground mb-1">Shipping Address</p>
                          <div className="text-sm" data-testid={`shipping-address-${order.id}`}>
                            <p>{order.shipping_address.address}</p>
                            <p>{order.shipping_address.city}, {order.shipping_address.state}</p>
                            <p>{order.shipping_address.pincode}</p>
                            <p className="mt-1">Ph: {order.shipping_address.phone}</p>
                          </div>
                        </div>
                      </div>

                      <div>
                        <p className="text-sm text-muted-foreground mb-1">Items</p>
                        <p className="text-sm" data-testid={`items-count-${order.id}`}>{order.items.length} item(s)</p>
                      </div>

                      <div>
                        <p className="text-sm text-muted-foreground mb-1">Total Amount</p>
                        <p className="text-2xl font-bold text-primary" data-testid={`order-total-${order.id}`}>₹{order.total_amount.toFixed(2)}</p>
                      </div>
                    </div>
                  </div>
                </motion.div>
              ))}
            </div>
          ) : (
            <div className="text-center py-20" data-testid="no-orders">
              <ShoppingBag className="h-16 w-16 mx-auto mb-4 text-muted-foreground" />
              <p className="text-xl text-muted-foreground">No orders yet</p>
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
