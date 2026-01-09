import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Package, Calendar, CreditCard, MapPin, Truck, ExternalLink } from 'lucide-react';
import { Button } from '../components/ui/button';
import { toast } from 'sonner';
import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export default function Orders() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchOrders();
  }, []);

  const fetchOrders = async () => {
    const token = localStorage.getItem('token');
    try {
      const response = await axios.get(`${API}/orders`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setOrders(response.data);
    } catch (error) {
      toast.error('Failed to fetch orders');
    } finally {
      setLoading(false);
    }
  };

  const getCourierTrackingUrl = (courier, trackingNumber) => {
    const urls = {
      bluedart: `https://www.bluedart.com/web/guest/trackdartresult?trackFor=0&trackNo=${trackingNumber}`,
      delhivery: `https://www.delhivery.com/track/package/${trackingNumber}`,
      dtdc: `https://www.dtdc.in/tracking.asp`,
      ecom: `https://ecomexpress.in/tracking/?awb_field=${trackingNumber}`,
      fedex: `https://www.fedex.com/fedextrack/?tracknumbers=${trackingNumber}`,
      indiapost: `https://www.indiapost.gov.in/_layouts/15/dop.portal.tracking/trackconsignment.aspx`,
      professional: `https://www.tpcindia.com/`,
      shadowfax: `https://shadowfax.in/track-order/?order_id=${trackingNumber}`,
      xpressbees: `https://www.xpressbees.com/shipment/tracking?tracking_id=${trackingNumber}`
    };
    return urls[courier] || '#';
  };

  const getStatusColor = (status) => {
    const colors = {
      placed: 'bg-blue-500/10 text-blue-500 border-blue-500/30',
      confirmed: 'bg-green-500/10 text-green-500 border-green-500/30',
      packed: 'bg-yellow-500/10 text-yellow-500 border-yellow-500/30',
      shipped: 'bg-purple-500/10 text-purple-500 border-purple-500/30',
      delivered: 'bg-accent/10 text-accent border-accent/30',
      cancelled: 'bg-destructive/10 text-destructive border-destructive/30'
    };
    return colors[status] || 'bg-primary/10 text-primary border-primary/30';
  };

  const getStatusSteps = () => {
    return ['placed', 'confirmed', 'packed', 'shipped', 'delivered'];
  };

  const getStatusProgress = (currentStatus) => {
    const steps = getStatusSteps();
    const currentIndex = steps.indexOf(currentStatus);
    return ((currentIndex + 1) / steps.length) * 100;
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center pt-20" data-testid="loading">
        <div className="text-center">
          <Package className="h-16 w-16 mx-auto mb-4 text-primary animate-pulse" />
          <p className="text-muted-foreground">Loading orders...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen pt-32 px-6 md:px-12 pb-20" data-testid="orders-page">
      <div className="max-w-7xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <h1 className="text-4xl md:text-5xl font-semibold tracking-tight mb-12" data-testid="orders-title">My Orders</h1>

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
                  <div className="grid md:grid-cols-2 gap-6">
                    <div className="space-y-4">
                      <div className="flex items-center gap-3">
                        <Package className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Order ID</p>
                          <p className="font-mono text-sm" data-testid={`order-id-${order.id}`}>{order.id.slice(0, 8).toUpperCase()}</p>
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <Calendar className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Order Date</p>
                          <p className="text-sm" data-testid={`order-date-${order.id}`}>
                            {new Date(order.created_at).toLocaleDateString('en-IN', {
                              year: 'numeric',
                              month: 'long',
                              day: 'numeric'
                            })}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <CreditCard className="h-5 w-5 text-primary" />
                        <div>
                          <p className="text-sm text-muted-foreground">Payment Method</p>
                          <p className="text-sm capitalize" data-testid={`payment-method-${order.id}`}>
                            {order.payment_method === 'cod' ? 'Cash on Delivery' : 'Online Payment'}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-start gap-3">
                        <MapPin className="h-5 w-5 text-primary mt-1" />
                        <div>
                          <p className="text-sm text-muted-foreground">Shipping Address</p>
                          <div className="text-sm" data-testid={`shipping-address-${order.id}`}>
                            <p>{order.shipping_address.fullName}</p>
                            <p>{order.shipping_address.address}</p>
                            <p>{order.shipping_address.city}, {order.shipping_address.state} - {order.shipping_address.pincode}</p>
                            <p>Phone: {order.shipping_address.phone}</p>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="space-y-4">
                      <div>
                        <p className="text-sm text-muted-foreground mb-2">Order Status</p>
                        <span className={`inline-flex px-4 py-2 rounded-full font-semibold text-sm border ${getStatusColor(order.order_status)}`} data-testid={`order-status-${order.id}`}>
                          {order.order_status.toUpperCase()}
                        </span>
                      </div>

                      {order.order_status !== 'cancelled' && (
                        <div>
                          <p className="text-sm text-muted-foreground mb-2">Progress</p>
                          <div className="w-full bg-muted rounded-full h-2">
                            <div 
                              className="bg-primary h-2 rounded-full transition-all duration-500"
                              style={{ width: `${getStatusProgress(order.order_status)}%` }}
                            />
                          </div>
                          <div className="flex justify-between text-xs text-muted-foreground mt-2">
                            {getStatusSteps().map((step) => (
                              <span key={step} className={order.order_status === step ? 'text-primary font-semibold' : ''}>
                                {step.charAt(0).toUpperCase() + step.slice(1)}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {(order.order_status === 'shipped' || order.order_status === 'delivered') && order.tracking_number && (
                        <div className="pt-4 border-t border-white/10">
                          <div className="flex items-center gap-2 mb-3">
                            <Truck className="h-5 w-5 text-primary" />
                            <p className="text-sm font-semibold">Tracking Information</p>
                          </div>
                          <div className="space-y-2">
                            <div>
                              <p className="text-xs text-muted-foreground">Courier Service</p>
                              <p className="text-sm font-medium capitalize">{order.courier_service?.replace('_', ' ')}</p>
                            </div>
                            <div>
                              <p className="text-xs text-muted-foreground">Tracking Number</p>
                              <a
                                href={getCourierTrackingUrl(order.courier_service, order.tracking_number)}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-2 text-sm font-mono text-primary hover:text-primary/80 transition-colors duration-300"
                                data-testid={`tracking-link-${order.id}`}
                              >
                                {order.tracking_number}
                                <ExternalLink className="h-4 w-4" />
                              </a>
                            </div>
                            <Button
                              onClick={() => window.open(getCourierTrackingUrl(order.courier_service, order.tracking_number), '_blank')}
                              variant="outline"
                              size="sm"
                              className="w-full mt-2 rounded-full border-primary/30 text-primary hover:bg-primary/10"
                              data-testid={`track-shipment-${order.id}`}
                            >
                              <Truck className="h-4 w-4 mr-2" />
                              Track Shipment
                            </Button>
                          </div>
                        </div>
                      )}

                      <div>
                        <p className="text-sm text-muted-foreground mb-2">Payment Status</p>
                        <span className={`inline-flex px-4 py-2 rounded-full font-semibold text-sm ${
                          order.payment_status === 'paid' 
                            ? 'bg-accent/10 text-accent' 
                            : 'bg-yellow-500/10 text-yellow-500'
                        }`} data-testid={`payment-status-${order.id}`}>
                          {order.payment_status.toUpperCase()}
                        </span>
                      </div>

                      <div className="pt-4 border-t border-white/10">
                        <p className="text-sm text-muted-foreground mb-1">Total Amount</p>
                        <p className="text-3xl font-bold text-primary" data-testid={`order-total-${order.id}`}>₹{order.total_amount.toFixed(2)}</p>
                      </div>

                      <div>
                        <p className="text-sm text-muted-foreground mb-2">Items ({order.items.length})</p>
                        <div className="space-y-1">
                          {order.items.map((item, idx) => (
                            <p key={idx} className="text-sm" data-testid={`order-item-${order.id}-${idx}`}>
                              Product ID: {item.product_id.slice(0, 8)}... (Qty: {item.quantity})
                            </p>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                </motion.div>
              ))}
            </div>
          ) : (
            <div className="text-center py-20" data-testid="no-orders">
              <Package className="h-16 w-16 mx-auto mb-4 text-muted-foreground" />
              <p className="text-xl text-muted-foreground">No orders yet</p>
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
