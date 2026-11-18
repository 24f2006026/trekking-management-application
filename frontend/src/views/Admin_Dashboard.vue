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
const reportJobState = ref('')
const reminderJobState = ref('')
const reportMonth = ref('')
const reportBusy = ref(false)
const reminderBusy = ref(false)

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

const waitForBackgroundJob = async (taskId) => {
  for (let attempt = 0; attempt < 90; attempt += 1) {
    await new Promise(resolve => setTimeout(resolve, 1000))
    const response = await axios.get(`http://localhost:5000/api/tasks/${taskId}`, authHeaders())
    if (response.data.state === 'SUCCESS') return response.data
    if (response.data.state === 'FAILURE') {
      throw new Error(response.data.error || 'Background job failed')
    }
  }
  throw new Error('The job is still running. You can trigger it again later to generate a fresh report.')
}

const triggerMonthlyReport = async () => {
  if (reportBusy.value) return
  reportBusy.value = true
  reportJobState.value = 'Queueing the monthly report...'
  try {
    const response = await axios.post('http://localhost:5000/api/admin/reports/trigger', {}, authHeaders())
    reportJobState.value = 'Generating HTML and PDF report...'
    const task = await waitForBackgroundJob(response.data.task_id)
    reportMonth.value = task.result?.report_month || ''
    reportJobState.value = `Report ready for ${reportMonth.value}. Email status: ${task.result?.email_status || 'unknown'}.`
  } catch (error) {
    reportJobState.value = error.response?.data?.message || error.message || 'Report generation failed'
  } finally {
    reportBusy.value = false
  }
}

const triggerReminders = async () => {
  if (reminderBusy.value) return
  reminderBusy.value = true
  reminderJobState.value = 'Queueing reminder job...'
  try {
    const response = await axios.post('http://localhost:5000/api/admin/reminders', {}, authHeaders())
    const task = await waitForBackgroundJob(response.data.task_id)
    reminderJobState.value = `Reminder job finished: ${task.result?.sent || 0} sent, ${task.result?.failed || 0} failed, ${task.result?.skipped || 0} already sent today, ${task.result?.treks_checked || 0} treks checked.`
  } catch (error) {
    reminderJobState.value = error.response?.data?.message || error.message || 'Reminder job failed'
  } finally {
    reminderBusy.value = false
  }
}

const downloadMonthlyReport = async (format) => {
  if (!reportMonth.value) return
  const [year, month] = reportMonth.value.split('-')
  try {
    const response = await axios.get(
      `http://localhost:5000/api/admin/reports/monthly/${year}/${Number(month)}/${format}`,
      { ...authHeaders(), responseType: 'blob' }
    )
    const url = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = url
    link.download = `monthly_report_${year}_${month}.${format}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (error) {
    alert(error.response?.data?.message || `Could not download ${format.toUpperCase()} report`)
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
          <RouterLink
      to="/admin-add-trek"
      class="btn btn-success ms-2"
    >Add/Edit Trek</RouterLink>
      <h4>Manage Treks</h4>
      <table class="table table-striped">
        <thead><tr><th>ID</th><th>Name</th><th>Location</th><th>Staff</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="trek in treks" :key="trek.id">
            <td>{{ trek.id }}</td>
            <td>{{ trek.name }}</td>
            <td>{{ trek.location }}</td>
            <td>{{ trek.assigned_staff || 'Unassigned' }}</td>
            <td>{{ trek.status }}</td>
            <td>
              <!-- UNUSED: trek actions were moved to the dedicated trek management view. -->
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
        <thead><tr><th>ID</th><th>Trek</th><th>User</th><th>Dates</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="booking in bookings" :key="booking.id">
            <td>{{ booking.id }}</td>
            <td>{{ booking.trek_name }}</td>
            <td>{{ booking.user_name }}</td>
            <td>{{ booking.trek_start_date }} to {{ booking.trek_end_date }}</td>
            <td>{{ booking.status }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="activeTab === 'reports'">
      <h4>Statistics & Reports</h4>
      <div class="card p-3 mb-3">
        <h5 class="mb-2">Background jobs</h5>
        <div class="d-flex flex-wrap gap-2">
          <button class="btn btn-primary" :disabled="reportBusy" @click="triggerMonthlyReport">
            {{ reportBusy ? 'Generating report...' : 'Generate previous month report' }}
          </button>
          <button class="btn btn-outline-primary" :disabled="reminderBusy" @click="triggerReminders">
            {{ reminderBusy ? 'Sending reminders...' : 'Run trek reminders now' }}
          </button>
        </div>
        <p v-if="reportJobState" class="small text-muted mt-2 mb-1">{{ reportJobState }}</p>
        <div v-if="reportMonth" class="d-flex flex-wrap gap-2 mb-2">
          <button class="btn btn-sm btn-outline-success" @click="downloadMonthlyReport('html')">Download HTML report</button>
          <button class="btn btn-sm btn-outline-danger" @click="downloadMonthlyReport('pdf')">Download PDF report</button>
        </div>
        <p v-if="reminderJobState" class="small text-muted mb-0">{{ reminderJobState }}</p>
        <small class="text-muted mt-2">Automatic reminders run daily at 9:00 AM and the monthly report runs on the first day of each month at 9:15 AM (Asia/Kolkata).</small>
      </div>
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
      <h5 class="mt-3">Upcoming booked treks</h5>
      <p v-if="!reports.upcoming_bookings?.length" class="text-muted">No future bookings recorded.</p>
      <table v-else class="table table-striped">
        <thead><tr><th>Trek</th><th>Start date</th><th>User</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="booking in reports.upcoming_bookings" :key="booking.id">
            <td>{{ booking.trek_name }}</td>
            <td>{{ booking.start_date }}</td>
            <td>{{ booking.user_name }}</td>
            <td>{{ booking.status }}</td>
          </tr>
        </tbody>
      </table>
      <ul>
        <li v-for="staff in reports.staff_load || []" :key="staff.id">{{ staff.name }} - {{ staff.assigned_treks }} assigned treks</li>
      </ul>
    </div>
  </div>
</template>
<style scoped>

</style>