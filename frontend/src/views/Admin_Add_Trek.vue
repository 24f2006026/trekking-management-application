<script setup>
import { onMounted, ref } from 'vue'
import axios from 'axios'

const form = ref({
  name: '',
  location: '',
  difficulty: '',
  duration: '',
  description: '',
  total_slots: '',
  assigned_staff_id: '',
  status: '',
  start_date: '',
  end_date: '',
  // UNUSED: legacy staff-account fields are not used by trek creation.
  email: '',
  password: '',
  phone_number: '',
  role: ''
})

const treks = ref([])
const staffMembers = ref([])
const editingId = ref(null)
const authHeaders = () => ({
  headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
})

const resetForm = () => {
  editingId.value = null
  Object.assign(form.value, {
    name: '',
    location: '',
    difficulty: '',
    duration: "",
    description: '',
    total_slots: "",
    assigned_staff_id: '',
    status: '',
    start_date: '',
    end_date: '',
    // UNUSED: legacy staff-account fields are not used by trek reset or submission.
    email: '',
    password: '',
    phone_number: '',
    role: ''
  })
}

const loadTreks = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/admin/treks', authHeaders())
    treks.value = response.data
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to load treks')
  }
}

const loadStaff = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/admin/staff', authHeaders())
    staffMembers.value = response.data.filter(staff => !staff.blacklist)
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to load staff')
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
}

const submitTrek = async () => {
  try {
    if (editingId.value) {
      await axios.put(`http://localhost:5000/api/admin/treks/${editingId.value}`, form.value, authHeaders())
    } else {
      await axios.post('http://localhost:5000/api/admin/treks', form.value, authHeaders())
    }
    alert(editingId.value ? 'Trek updated successfully' : 'Trek created successfully')
    resetForm()
    await loadTreks()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to save trek')
  }
}

const deleteTrek = async (trekId) => {
  try {
    if (!window.confirm('Delete this trek and all of its bookings?')) return
    const response = await axios.delete(`http://localhost:5000/api/admin/treks/${trekId}`, authHeaders())
    alert(response.data.message)
    await loadTreks()
  } catch (error) {
    console.error('Failed to delete trek:', error)
    const status = error.response?.status
    const message = error.response?.data?.message
    alert(status ? `Failed to delete trek (${status}): ${message || 'Request failed'}` : 'Failed to delete trek: no response from backend')
  }
}

onMounted(() => Promise.all([loadTreks(), loadStaff()]))
</script>
<template>
  <div class="container mt-4">
    <h2>Manage Treks</h2>
    <form @submit.prevent="submitTrek" class="row g-2 mb-4">
        <div class="col-md-3"><input v-model="form.name" class="form-control" placeholder="Name" required /></div>
        <div class="col-md-2"><input v-model="form.location" class="form-control" placeholder="Location" required /></div>
        <div class="col-md-2"><input v-model="form.difficulty" class="form-control" placeholder="Difficulty" required /></div>
        <div class="col-md-1"><input v-model.number="form.duration" type="number" class="form-control" placeholder="Duration" /></div>
        <div class="col-md-2"><input v-model.number="form.total_slots" type="number" class="form-control" placeholder="Slots" /></div>
        <div class="col-md-2"><input v-model="form.status" class="form-control" placeholder="Status" /></div>
        <div class="col-md-3"><input v-model="form.start_date" type="date" class="form-control" required /></div>
        <div class="col-md-3"><input v-model="form.end_date" type="date" class="form-control" required /></div>
        <div class="col-md-3">
          <select v-model="form.assigned_staff_id" class="form-select">
            <option value="">Unassigned</option>
            <option v-for="staff in staffMembers" :key="staff.id" :value="staff.id">
              {{ staff.name }} (ID: {{ staff.id }})
            </option>
          </select>
        </div>
        <div class="col-md-12"><textarea v-model="form.description" class="form-control" placeholder="Description"></textarea></div>
        <div class="col-md-12">
          <button class="btn btn-success" type="submit">{{ editingId ? 'Update Trek' : 'Create Trek' }}</button>
          <button class="btn btn-secondary ms-2" type="button" @click="resetForm">Reset</button>
        </div>
    </form>

    <div class="table-responsive">
      <table class="table table-striped">
        <thead>
          <tr><th>ID</th><th>Name</th><th>Location</th><th>Status</th><th>Action</th></tr>
        </thead>
        <tbody>
          <tr v-for="trek in treks" :key="trek.id">
            <td>{{ trek.id }}</td>
            <td>{{ trek.name }}</td>
            <td>{{ trek.location }}</td>
            <td>{{ trek.status }}</td>
            <td>
              <button class="btn btn-sm btn-warning me-2" @click="editTrek(trek)">Edit</button>
              <button class="btn btn-sm btn-danger" @click="deleteTrek(trek.id)">Remove</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
<style scoped>
</style>