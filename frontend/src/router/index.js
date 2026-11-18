import { createRouter, createWebHistory } from 'vue-router';
import Home from '@/views/Home.vue';
import SignUp from '@/views/SignUp.vue';
import Login from '@/views/Login.vue';
import AdminDashboard from '@/views/Admin_Dashboard.vue';
import StaffDashboard from '@/views/Staff_Dasboard.vue';
import Userdashboard from '@/views/Userdashboard.vue';
import AdminAddStaff from '@/views/Admin_Add_Staff.vue';
import Admin_Add_Trek from '@/views/Admin_Add_Trek.vue';
import about from '@/views/about.vue';
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'Home',
      component: Home,
    },
    {
      path: '/signup',
      name: 'signup',
      component: SignUp,
    },
    {
      path: '/login',
      name: 'login',
      component: Login,
    },
    {
      path: '/admin-dashboard',
      name: 'admin-dashboard',
      component: AdminDashboard,
    },
    {
      path: '/staff-dashboard',
      name: 'staff-dashboard',
      component: StaffDashboard,
    },
    {
      path: '/user-dashboard',
      name: 'user-dashboard',
      component: Userdashboard,
    },
    {
      path: '/admin-add-staff',
      name: 'admin-add-staff',
      component: AdminAddStaff,
    },
    {
      path: '/admin-add-trek',
      name: 'admin-add-trek',
      component: Admin_Add_Trek,
    },
    {
      path: '/about',
      name: 'about',
      component: about,
    },
  ],
});

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  const role = localStorage.getItem('role')
  const protectedRoutes = {
    '/admin-dashboard': 'admin',
    '/admin-add-staff': 'admin',
    '/admin-add-trek': 'admin',
    '/staff-dashboard': 'staff',
    '/user-dashboard': 'user',
  }
  const requiredRole = protectedRoutes[to.path]

  if (!requiredRole) return true
  if (!token || !role) return '/login'
  if (role !== requiredRole) return '/'
  return true
})

export default router;

