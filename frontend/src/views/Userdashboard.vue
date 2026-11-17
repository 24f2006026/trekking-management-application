<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'

const dashboard = ref({ user: {}, bookings: [], available_treks: [] })
const filters = ref({ difficulty: '', location: '', duration: '' })
const profileForm = ref({ name: '', email: '', phone_number: '' })
const exportState = ref('')

const authHeaders = () => ({ headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } })

const loadDashboard = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/user/dashboard', authHeaders())
    dashboard.value = response.data
    profileForm.value = {
      name: response.data.user?.name || '',
      email: response.data.user?.email || '',
      phone_number: response.data.user?.phone_number || ''
    }
  } catch (error) {
    console.error('Failed to load user dashboard', error)
  }
}

const searchTreks = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/treks', {
      params: filters.value,
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
    })
    dashboard.value.available_treks = response.data
  } catch (error) {
    console.error('Failed to search treks', error)
  }
}

const bookTrek = async (trekId) => {
  try {
    const response = await axios.post('http://localhost:5000/api/user/bookings', { trek_id: trekId }, authHeaders())
    alert(response.data.message)
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Booking failed')
  }
}

const cancelBooking = async (bookingId) => {
  try {
    const response = await axios.post(`http://localhost:5000/api/user/bookings/${bookingId}/cancel`, {}, authHeaders())
    alert(response.data.message)
    await loadDashboard()
  } catch (error) {
    alert(error.response?.data?.message || 'Cancellation failed')
  }
}

const updateProfile = async () => {
  try {
    const response = await axios.put('http://localhost:5000/api/profile', profileForm.value, authHeaders())
    dashboard.value.user = response.data.user
    alert(response.data.message)
  } catch (error) {
    alert(error.response?.data?.message || 'Profile update failed')
  }
}

const exportHistory = async () => {
  try {
    exportState.value = 'Starting export...'
    const response = await axios.post('http://localhost:5000/api/user/export-history', {}, authHeaders())
    const taskId = response.data.task_id
    let task

    for (let attempt = 0; attempt < 30; attempt += 1) {
      await new Promise(resolve => setTimeout(resolve, 1000))
      const taskResponse = await axios.get(`http://localhost:5000/api/tasks/${taskId}`, authHeaders())
      task = taskResponse.data
      if (task.state === 'SUCCESS') break
      if (task.state === 'FAILURE') throw new Error('Export job failed')
    }

    if (task?.state !== 'SUCCESS') throw new Error('Export is taking longer than expected')

    const fileResponse = await axios.get(
      `http://localhost:5000/api/user/export-history/${taskId}/download`,
      { ...authHeaders(), responseType: 'blob' }
    )
    const url = URL.createObjectURL(fileResponse.data)
    const link = document.createElement('a')
    link.href = url
    link.download = 'trek-history.csv'
    link.click()
    URL.revokeObjectURL(url)
    exportState.value = 'Export downloaded'
  } catch (error) {
    exportState.value = ''
    alert(error.response?.data?.message || error.message || 'Export failed')
  }
}

onMounted(() => {
  loadDashboard()
})
</script>

<template>
  <div class="container mt-4">
    <h2>Welcome, {{ dashboard.user?.name || 'Trekker' }}</h2>

    <div class="card p-3 mb-3">
      <h4>My Profile</h4>
      <form class="row g-2" @submit.prevent="updateProfile">
        <div class="col-md-4">
          <label class="form-label">Name</label>
          <input v-model="profileForm.name" class="form-control" required />
        </div>
        <div class="col-md-4">
          <label class="form-label">Email</label>
          <input v-model="profileForm.email" type="email" class="form-control" required />
        </div>
        <div class="col-md-4">
          <label class="form-label">Phone Number</label>
          <input v-model="profileForm.phone_number" class="form-control" />
        </div>
        <div class="col-12">
          <button class="btn btn-outline-success" type="submit">Update Profile</button>
        </div>
      </form>
    </div>

    <div class="card p-3 mb-3">
      <h4>Find Treks</h4>
      <div class="row g-2">
        <div class="col-md-4">
          <input v-model="filters.difficulty" class="form-control" placeholder="Difficulty" />
        </div>
        <div class="col-md-4">
          <input v-model="filters.location" class="form-control" placeholder="Location" />
        </div>
        <div class="col-md-2">
          <input v-model="filters.duration" type="number" class="form-control" placeholder="Max Days" />
        </div>
        <div class="col-md-2">
          <button class="btn btn-primary w-100" @click="searchTreks">Search</button>
        </div>
      </div>
    </div>

    <div class="card p-3 mb-3">
      <h4>Available Treks</h4>
      <table class="table table-striped">
        <thead><tr><th>Name</th><th>Location</th><th>Difficulty</th><th>Duration</th><th>Slots</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>
          <tr v-for="trek in dashboard.available_treks" :key="trek.id">
            <td>{{ trek.name }}</td>
            <td>{{ trek.location }}</td>
            <td>{{ trek.difficulty }}</td>
            <td>{{ trek.duration }}</td>
            <td>{{ trek.available_slots }} / {{ trek.total_slots }}</td>
            <td>{{ trek.status }}</td>
            <td>
              <button
                class="btn btn-success btn-sm"
                :disabled="trek.status !== 'Open' || trek.available_slots <= 0"
                @click="bookTrek(trek.id)"
              >
                {{ trek.status !== 'Open' ? 'Not Open' : trek.available_slots <= 0 ? 'Full' : 'Book' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card p-3">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <h4 class="mb-0">Your Bookings</h4>
        <button class="btn btn-outline-primary btn-sm" @click="exportHistory">
          Export History
        </button>
      </div>
      <p v-if="exportState" class="small text-muted">{{ exportState }}</p>
      <table class="table table-striped">
        <thead><tr><th>Trek</th><th>Status</th><th>Booked On</th><th>Action</th></tr></thead>
        <tbody>
          <tr v-for="booking in dashboard.bookings" :key="booking.id">
            <td>{{ booking.trek_name }}</td>
            <td>{{ booking.status }}</td>
            <td>{{ booking.booking_date }}</td>
            <td>
              <button
                v-if="booking.status === 'Booked'"
                class="btn btn-outline-danger btn-sm"
                @click="cancelBooking(booking.id)"
              >
                Cancel
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
<style scoped></style>