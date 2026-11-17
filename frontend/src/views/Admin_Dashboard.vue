<script setup>
import { ref, onMounted, computed } from 'vue'
import axios from 'axios'
import { Doughnut, Bar } from 'vue-chartjs'
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, BarElement } from 'chart.js'

ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, BarElement)

const stats = ref({ counts: {} })
const treks = ref([])
const users = ref([])
const staffMembers = ref([])
const bookings = ref([])
const reports = ref({})
const query = ref('')

const popularTrekData = computed(() => {
  const labels = (reports.value.popular_treks || []).map(item => item.name)
  const values = (reports.value.popular_treks || []).map(item => item.participants)
  return {
    labels,
    datasets: [{
      label: 'Participants',
      data: values,
      backgroundColor: ['#198754', '#20c997', '#0d6efd', '#fd7e14']
    }]
  }
})

const monthlyTrendData = computed(() => {
  const labels = (reports.value.monthly_trends || []).map(item => item.month)
  const values = (reports.value.monthly_trends || []).map(item => item.participants)
  return {
    labels,
    datasets: [{
      label: 'Monthly Participation',
      data: values,
      backgroundColor: '#198754'
    }]
  }
})
const activeTab = ref('overview')
const form = ref({
  name: '',
  location: '',
  difficulty: 'Easy',
  duration: 1,
  description: '',
  total_slots: 10,
  assigned_staff_id: '',
  status: 'Pending',
  start_date: '',
  end_date: '',
  email: '',
  password: '',
  phone_number: '',
  role: 'staff'
})
const editingId = ref(null)
const addingStaffId = ref(null)
const resetForm = () => {
  Object.assign(form.value, {
    name: '',
    location: '',
    difficulty: 'Easy',
    duration: 1,
    description: '',
    total_slots: 10,
    assigned_staff_id: '',
    status: 'Pending',
    start_date: '',
    end_date: '',
    email: '',
    password: '',
    phone_number: '',
    role: 'staff'
  })
  editingId.value = null
  addingStaffId.value = null
}
const authHeaders = () => ({
  headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
})

const loadDashboard = async () => {
  try {
    const [statsRes, treksRes, usersRes, staffRes, bookingsRes, reportsRes] = await Promise.all([
      axios.get('http://localhost:5000/api/admin/dashboard', authHeaders()),
      axios.get('http://localhost:5000/api/admin/treks', authHeaders()),
      axios.get('http://localhost:5000/api/admin/users', authHeaders()),
      axios.get('http://localhost:5000/api/admin/staff', authHeaders()),
      axios.get('http://localhost:5000/api/admin/bookings', authHeaders()),
      axios.get('http://localhost:5000/api/admin/reports', authHeaders())
    ])

    stats.value = statsRes.data
    treks.value = treksRes.data
    users.value = usersRes.data
    staffMembers.value = staffRes.data
    bookings.value = bookingsRes.data
    reports.value = reportsRes.data
  } catch (error) {
    console.error('Error loading admin dashboard:', error)
  }
}

const search = async () => {
  try {
    const [treksRes, usersRes, staffRes] = await Promise.all([
      axios.get(`http://localhost:5000/api/admin/treks?q=${query.value}`, authHeaders()),
      axios.get(`http://localhost:5000/api/admin/users?q=${query.value}`, authHeaders()),
      axios.get(`http://localhost:5000/api/admin/staff?q=${query.value}`, authHeaders())
    ])
    treks.value = treksRes.data
    users.value = usersRes.data
    staffMembers.value = staffRes.data
  } catch (error) {
    console.error('Search failed:', error)
  }
}



const editTrek = (trek) => {
  editingId.value = trek.id
  Object.assign(form.value, {
    name: trek.name,
    location: trek.location,
    difficulty: trek.difficulty,
    duration: trek.duration,
    description: trek.description || '',
    total_slots: trek.total_slots,
    assigned_staff_id: trek.assigned_staff_id || '',
    status: trek.status,
    start_date: trek.start_date,
    end_date: trek.end_date
  })
  activeTab.value = 'treks'
}

const deleteTrek = async (id) => {
  try {
    await axios.delete(`http://localhost:5000/api/admin/treks/${id}`, authHeaders())
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to delete trek')
  }
}

const addStaff = async () => {
  try {
    if (addingStaffId.value) {
      await axios.put(`http://localhost:5000/api/admin/staff/${addingStaffId.value}`, form.value, authHeaders())
    } else {
      await axios.post('http://localhost:5000/api/admin/staff', form.value, authHeaders())
    }
    resetForm()
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to save staff')
  }
}

const toggleUserBlacklist = async (user) => {
  try {
    await axios.post(`http://localhost:5000/api/admin/users/${user.id}/blacklist`, { blacklist: !user.blacklist }, authHeaders())
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to update user status')
  }
}

const toggleStaffBlacklist = async (staff) => {
  try {
    await axios.post(`http://localhost:5000/api/admin/staff/${staff.id}/blacklist`, { blacklist: !staff.blacklist }, authHeaders())
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to update staff status')
  }
}

onMounted(() => {
  loadDashboard()
})
</script>

<template>
  <div class="container mt-4">
    <h2>Admin Dashboard</h2>
    <div class="mb-3">
      <input v-model="query" class="form-control" placeholder="Search treks, staff, or users by name or ID" />
      <button class="btn btn-primary mt-2" @click="search">Search</button>
    </div>

    <div class="row g-3 mb-4">
      <div class="col-md-3">
        <div class="card p-3">
          <h5>Total Treks</h5>
          <p class="display-6">{{ stats.counts.treks || 0 }}</p>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card p-3">
          <h5>Total Users</h5>
          <p class="display-6">{{ stats.counts.users || 0 }}</p>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card p-3">
          <h5>Total Staff</h5>
          <p class="display-6">{{ stats.counts.staff || 0 }}</p>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card p-3">
          <h5>Bookings</h5>
          <p class="display-6">{{ stats.counts.bookings || 0 }}</p>
        </div>
      </div>
    </div>

    <ul class="nav nav-tabs mb-3">
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'overview'}" @click="activeTab = 'overview'">Overview</button></li>
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'treks'}" @click="activeTab = 'treks'">Treks</button></li>
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'staff'}" @click="activeTab = 'staff'">Staff</button></li>
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'users'}" @click="activeTab = 'users'">Users</button></li>
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'bookings'}" @click="activeTab = 'bookings'">Bookings</button></li>
      <li class="nav-item"><button class="nav-link" :class="{active: activeTab === 'reports'}" @click="activeTab = 'reports'">Reports</button></li>
    </ul>

    <div v-if="activeTab === 'overview'">
      <h4>System Overview</h4>
      <div class="row g-3 mb-4">
        <div class="col-md-6">
          <div class="card p-3 h-100">
            <h5>Popular Treks</h5>
            <Doughnut :data="popularTrekData" :options="{ responsive: true }" />
          </div>
        </div>
        <div class="col-md-6">
          <div class="card p-3 h-100">
            <h5>Monthly Participation</h5>
            <Bar :data="monthlyTrendData" :options="{ responsive: true }" />
          </div>
        </div>
      </div>
      <p>Pending treks: {{ stats.counts.pending_treks || 0 }}</p>
      <p>Active treks: {{ stats.counts.active_treks || 0 }}</p>
    </div>

    <div v-if="activeTab === 'treks'">
      <h4>Manage Treks</h4>
      <table class="table table-striped">
        <thead><tr><th>ID</th><th>Name</th><th>Location</th><th>Staff</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          <tr v-for="trek in treks" :key="trek.id">
            <td>{{ trek.id }}</td>
            <td>{{ trek.name }}</td>
            <td>{{ trek.location }}</td>
            <td>{{ trek.assigned_staff || 'Unassigned' }}</td>
            <td>{{ trek.status }}</td>
            <td>
              <button class="btn btn-sm btn-warning me-2" @click="editTrek(trek)">Edit</button>
              <button class="btn btn-sm btn-danger" @click="deleteTrek(trek.id)">Remove</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="activeTab === 'staff'">
      <h4>Manage Staff</h4>
    <RouterLink
      to="/admin-add-staff"
      class="btn btn-success ms-2"
    >
      Add Staff
    </RouterLink>

      <table class="table table-striped">
        <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          <tr v-for="staff in staffMembers" :key="staff.id">
            <td>{{ staff.id }}</td>
            <td>{{ staff.name }}</td>
            <td>{{ staff.email }}</td>
            <td>{{ staff.blacklist ? 'Inactive' : 'Active' }}</td>
            <td>
              <button class="btn btn-sm btn-secondary" @click="toggleStaffBlacklist(staff)">{{ staff.blacklist ? 'Activate' : 'Deactivate' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="activeTab === 'users'">
      <h4>Manage Users</h4>
      <table class="table table-striped">
        <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          <tr v-for="user in users" :key="user.id">
            <td>{{ user.id }}</td>
            <td>{{ user.name }}</td>
            <td>{{ user.email }}</td>
            <td>{{ user.blacklist ? 'Inactive' : 'Active' }}</td>
            <td>
              <button class="btn btn-sm btn-secondary" @click="toggleUserBlacklist(user)">{{ user.blacklist ? 'Activate' : 'Deactivate' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="activeTab === 'bookings'">
      <h4>Booking Records</h4>
      <table class="table table-striped">
        <thead><tr><th>ID</th><th>Trek</th><th>User</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="booking in bookings" :key="booking.id">
            <td>{{ booking.id }}</td>
            <td>{{ booking.trek_name }}</td>
            <td>{{ booking.user_name }}</td>
            <td>{{ booking.status }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="activeTab === 'reports'">
      <h4>Statistics & Reports</h4>
      <div class="row g-3 mb-4">
        <div class="col-md-6">
          <div class="card p-3 h-100">
            <h5>Popular Treks</h5>
            <Doughnut :data="popularTrekData" :options="{ responsive: true }" />
          </div>
        </div>
        <div class="col-md-6">
          <div class="card p-3 h-100">
            <h5>Monthly Participation</h5>
            <Bar :data="monthlyTrendData" :options="{ responsive: true }" />
          </div>
        </div>
      </div>
      <p>Pending: {{ reports.status_summary?.pending || 0 }}</p>
      <p>Active: {{ reports.status_summary?.active || 0 }}</p>
      <p>Completed: {{ reports.status_summary?.completed || 0 }}</p>
      <p>Booking Status - Booked: {{ reports.booking_status?.booked || 0 }}, Cancelled: {{ reports.booking_status?.cancelled || 0 }}, Completed: {{ reports.booking_status?.completed || 0 }}</p>
      <ul>
        <li v-for="staff in reports.staff_load || []" :key="staff.id">{{ staff.name }} - {{ staff.assigned_treks }} assigned treks</li>
      </ul>
    </div>
  </div>
</template>
<style scoped>

</style>