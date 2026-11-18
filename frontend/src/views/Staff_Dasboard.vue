<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'

const dashboard = ref({ counts: {}, treks: [] })
const router = useRouter()
const selectedTrekId = ref(null)
const participants = ref([])
const form = ref({ total_slots: 0, status: 'Open' })

const authHeaders = () => ({ headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } })

const selectTrek = (trek) => {
  selectedTrekId.value = trek?.id || null
  form.value = {
    total_slots: trek?.total_slots || 0,
    status: trek?.status || 'Open'
  }
}

const handleTrekChange = async () => {
  const trek = dashboard.value.treks.find(item => item.id === selectedTrekId.value)
  selectTrek(trek)
  await loadParticipants(selectedTrekId.value)
}

const loadDashboard = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/staff/dashboard', authHeaders())
    dashboard.value = response.data
    if (response.data.treks.length) {
      selectTrek(response.data.treks[0])
      await loadParticipants(response.data.treks[0].id)
    }
  } catch (error) {
    console.error('Failed to load staff dashboard', error)
    if (error.response?.status === 403) {
      localStorage.removeItem('token')
      localStorage.removeItem('role')
      await router.replace('/login')
    }
  }
}

const loadParticipants = async (trekId) => {
  try {
    const response = await axios.get(`http://localhost:5000/api/staff/treks/${trekId}/participants`, authHeaders())
    participants.value = response.data
  } catch (error) {
    console.error('Failed to load participants', error)
  }
}

const updateTrek = async () => {
  try {
    await axios.put(`http://localhost:5000/api/staff/treks/${selectedTrekId.value}`, form.value, authHeaders())
    await loadDashboard()
  } catch (error) {
    console.error('Failed to update trek', error)
  }
}

const updateParticipantStatus = async (participant) => {
  try {
    await axios.put(
      `http://localhost:5000/api/staff/treks/${selectedTrekId.value}/participants/${participant.booking_id}`,
      {
        status: participant.status,
        completion_details: participant.status === 'Completed'
          ? 'Completed successfully'
          : undefined
      },
      authHeaders()
    )
    await loadParticipants(selectedTrekId.value)
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to update participant status')
    await loadParticipants(selectedTrekId.value)
  }
}

onMounted(() => {
  loadDashboard()
})
</script>

<template>
  <div class="container mt-4">
    <h2>Staff Dashboard</h2>
    <p>Welcome, {{ dashboard.staff?.name || 'Staff' }}.</p>

    <div class="row g-3 mb-4">
      <div class="col-md-6">
        <div class="card p-3">
          <h5>Assigned Treks</h5>
          <p class="display-6">{{ dashboard.counts?.assigned_treks || 0 }}</p>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card p-3">
          <h5>Registered Trekkers</h5>
          <p class="display-6">{{ dashboard.counts?.registered_trekkers || 0 }}</p>
        </div>
      </div>
    </div>

    <div class="mb-3">
      <label class="form-label">Select Trek</label>
      <select
        v-model="selectedTrekId"
        class="form-select"
        @change="handleTrekChange"
      >
        <option v-for="trek in dashboard.treks" :key="trek.id" :value="trek.id">
          {{ trek.name }}
        </option>
      </select>
    </div>

    <div class="card p-3 mb-3">
      <h4>Manage Assigned Trek</h4>
      <div class="row g-2">
        <div class="col-md-4">
          <label class="form-label">Available Slots</label>
          <input v-model.number="form.total_slots" type="number" class="form-control" />
        </div>
        <div class="col-md-4">
          <label class="form-label">Status</label>
          <select v-model="form.status" class="form-select">
            <option value="Open">Open</option>
            <option value="Closed">Closed</option>
            <option value="Ongoing">Ongoing</option>
            <option value="Completed">Completed</option>
          </select>
        </div>
        <div class="col-md-4 d-flex align-items-end">
          <button class="btn btn-success w-100" @click="updateTrek">Update Trek</button>
        </div>
      </div>
    </div>

    <div class="card p-3">
      <h4>Registered Trekkers</h4>
      <table class="table table-striped">
        <thead>
          <tr><th>Name</th><th>Email</th><th>Status</th><th>Action</th></tr>
        </thead>
        <tbody>
          <tr v-for="participant in participants" :key="participant.booking_id">
            <td>{{ participant.name }}</td>
            <td>{{ participant.email }}</td>
            <td>
              <select v-model="participant.status" class="form-select form-select-sm">
                <option value="Booked">Booked</option>
                <option value="Cancelled">Cancelled</option>
                <option value="Completed">Completed</option>
              </select>
            </td>
            <td>
              <button class="btn btn-sm btn-primary" @click="updateParticipantStatus(participant)">
                Save
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
<style scoped></style>
