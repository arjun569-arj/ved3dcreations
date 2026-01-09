import requests
import sys
import json
from datetime import datetime

class ThreeDStoreAPITester:
    def __init__(self, base_url="https://threedy-market-7.preview.emergentagent.com/api"):
        self.base_url = base_url
        self.admin_token = None
        self.user_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_category_id = None
        self.created_product_id = None

    def run_test(self, name, method, endpoint, expected_status, data=None, token=None):
        """Run a single API test"""
        url = f"{self.base_url}/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=10)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=10)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers, timeout=10)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=10)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return True, response.json()
                except:
                    return True, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    print(f"   Response: {response.text}")
                except:
                    pass
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_admin_login(self):
        """Test admin login"""
        success, response = self.run_test(
            "Admin Login",
            "POST",
            "auth/login",
            200,
            data={"email": "admin@3dstore.com", "password": "Admin@123"}
        )
        if success and 'token' in response:
            self.admin_token = response['token']
            print(f"   Admin token received: {self.admin_token[:20]}...")
            return True
        return False

    def test_user_registration(self):
        """Test user registration"""
        timestamp = datetime.now().strftime('%H%M%S')
        success, response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data={
                "email": f"test{timestamp}@user.com",
                "password": "Test@123",
                "name": "Test User"
            }
        )
        if success and 'token' in response:
            self.user_token = response['token']
            print(f"   User token received: {self.user_token[:20]}...")
            return True
        return False

    def test_user_login(self):
        """Test user login with existing user"""
        success, response = self.run_test(
            "User Login",
            "POST",
            "auth/login",
            200,
            data={"email": "test@user.com", "password": "Test@123"}
        )
        if success and 'token' in response:
            self.user_token = response['token']
            print(f"   User login token: {self.user_token[:20]}...")
            return True
        return False

    def test_create_categories(self):
        """Create test categories"""
        categories = [
            {"name": "Keychains", "description": "3D printed keychains"},
            {"name": "Toys", "description": "3D printed toys"},
            {"name": "Mobile Stand", "description": "Phone holders and stands"},
            {"name": "Laptop Stand", "description": "Laptop stands and accessories"},
            {"name": "Vase", "description": "Decorative vases"}
        ]
        
        for category in categories:
            success, response = self.run_test(
                f"Create Category: {category['name']}",
                "POST",
                "categories",
                200,
                data=category,
                token=self.admin_token
            )
            if success and not self.created_category_id:
                self.created_category_id = response.get('id')
                print(f"   First category ID: {self.created_category_id}")

    def test_get_categories(self):
        """Test getting categories list"""
        success, response = self.run_test(
            "Get Categories",
            "GET",
            "categories",
            200
        )
        if success:
            print(f"   Found {len(response)} categories")
        return success

    def test_create_product(self):
        """Create a test product"""
        if not self.created_category_id:
            print("❌ No category ID available for product creation")
            return False

        product_data = {
            "name": "Dragon Keychain",
            "description": "3D printed articulated dragon keychain",
            "price": 499,
            "category_id": self.created_category_id,
            "youtube_url": "https://www.youtube.com/watch?v=test"
        }

        success, response = self.run_test(
            "Create Product",
            "POST",
            "products",
            200,
            data=product_data,
            token=self.admin_token
        )
        if success:
            self.created_product_id = response.get('id')
            print(f"   Product ID: {self.created_product_id}")
        return success

    def test_add_product_image(self):
        """Add image to product"""
        if not self.created_product_id:
            print("❌ No product ID available for image upload")
            return False

        success, response = self.run_test(
            "Add Product Image",
            "POST",
            f"products/{self.created_product_id}/images",
            200,
            data={"url": "https://via.placeholder.com/300x300.png?text=Dragon+Keychain"},
            token=self.admin_token
        )
        return success

    def test_get_products(self):
        """Test getting products list"""
        success, response = self.run_test(
            "Get Products",
            "GET",
            "products",
            200
        )
        if success:
            print(f"   Found {len(response)} products")
        return success

    def test_get_product_by_id(self):
        """Test getting specific product"""
        if not self.created_product_id:
            print("❌ No product ID available")
            return False

        success, response = self.run_test(
            "Get Product by ID",
            "GET",
            f"products/{self.created_product_id}",
            200
        )
        return success

    def test_update_product(self):
        """Test updating product"""
        if not self.created_product_id:
            print("❌ No product ID available")
            return False

        update_data = {
            "name": "Updated Dragon Keychain",
            "description": "Updated 3D printed articulated dragon keychain",
            "price": 599,
            "category_id": self.created_category_id,
            "youtube_url": "https://www.youtube.com/watch?v=updated"
        }

        success, response = self.run_test(
            "Update Product",
            "PUT",
            f"products/{self.created_product_id}",
            200,
            data=update_data,
            token=self.admin_token
        )
        return success

    def test_cart_operations(self):
        """Test cart operations"""
        if not self.created_product_id or not self.user_token:
            print("❌ Missing product ID or user token for cart operations")
            return False

        # Add to cart
        success1, _ = self.run_test(
            "Add to Cart",
            "POST",
            "cart/add",
            200,
            data={"product_id": self.created_product_id, "quantity": 2},
            token=self.user_token
        )

        # Get cart
        success2, cart_response = self.run_test(
            "Get Cart",
            "GET",
            "cart",
            200,
            token=self.user_token
        )

        # Remove from cart
        success3, _ = self.run_test(
            "Remove from Cart",
            "DELETE",
            f"cart/item/{self.created_product_id}",
            200,
            token=self.user_token
        )

        return success1 and success2 and success3

    def test_create_order(self):
        """Test order creation with COD"""
        if not self.created_product_id or not self.user_token:
            print("❌ Missing product ID or user token for order creation")
            return False

        # First add item to cart
        self.run_test(
            "Add to Cart for Order",
            "POST",
            "cart/add",
            200,
            data={"product_id": self.created_product_id, "quantity": 1},
            token=self.user_token
        )

        order_data = {
            "items": [{"product_id": self.created_product_id, "quantity": 1}],
            "payment_method": "cod",
            "total_amount": 499,
            "shipping_address": {
                "name": "Test User",
                "address": "123 Test Street",
                "city": "Test City",
                "state": "Test State",
                "pincode": "123456",
                "phone": "9876543210"
            }
        }

        success, response = self.run_test(
            "Create Order (COD)",
            "POST",
            "orders",
            200,
            data=order_data,
            token=self.user_token
        )
        return success

    def test_get_user_orders(self):
        """Test getting user orders"""
        success, response = self.run_test(
            "Get User Orders",
            "GET",
            "orders",
            200,
            token=self.user_token
        )
        if success:
            print(f"   Found {len(response)} user orders")
        return success

    def test_admin_endpoints(self):
        """Test admin-only endpoints"""
        # Admin stats
        success1, stats = self.run_test(
            "Admin Stats",
            "GET",
            "admin/stats",
            200,
            token=self.admin_token
        )
        if success1:
            print(f"   Stats: {stats}")

        # Admin users
        success2, users = self.run_test(
            "Admin Users",
            "GET",
            "admin/users",
            200,
            token=self.admin_token
        )
        if success2:
            print(f"   Found {len(users)} users")

        # Admin orders
        success3, orders = self.run_test(
            "Admin Orders",
            "GET",
            "admin/orders",
            200,
            token=self.admin_token
        )
        if success3:
            print(f"   Found {len(orders)} orders")

        return success1 and success2 and success3

    def test_auth_me(self):
        """Test auth/me endpoint"""
        success, response = self.run_test(
            "Auth Me (User)",
            "GET",
            "auth/me",
            200,
            token=self.user_token
        )
        return success

def main():
    print("🚀 Starting 3D Store API Testing...")
    tester = ThreeDStoreAPITester()

    # Test sequence
    tests = [
        ("Admin Authentication", tester.test_admin_login),
        ("User Registration", tester.test_user_registration),
        ("Category Management", tester.test_create_categories),
        ("Get Categories", tester.test_get_categories),
        ("Product Creation", tester.test_create_product),
        ("Add Product Image", tester.test_add_product_image),
        ("Get Products", tester.test_get_products),
        ("Get Product by ID", tester.test_get_product_by_id),
        ("Update Product", tester.test_update_product),
        ("Cart Operations", tester.test_cart_operations),
        ("Order Creation", tester.test_create_order),
        ("Get User Orders", tester.test_get_user_orders),
        ("Admin Endpoints", tester.test_admin_endpoints),
        ("Auth Me", tester.test_auth_me),
    ]

    failed_tests = []
    for test_name, test_func in tests:
        print(f"\n{'='*50}")
        print(f"🧪 {test_name}")
        print('='*50)
        try:
            if not test_func():
                failed_tests.append(test_name)
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {str(e)}")
            failed_tests.append(test_name)

    # Print final results
    print(f"\n{'='*60}")
    print(f"📊 FINAL RESULTS")
    print('='*60)
    print(f"Tests passed: {tester.tests_passed}/{tester.tests_run}")
    print(f"Success rate: {(tester.tests_passed/tester.tests_run)*100:.1f}%")
    
    if failed_tests:
        print(f"\n❌ Failed tests:")
        for test in failed_tests:
            print(f"   - {test}")
    else:
        print(f"\n✅ All tests passed!")

    return 0 if len(failed_tests) == 0 else 1

if __name__ == "__main__":
    sys.exit(main())