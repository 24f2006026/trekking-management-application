<script setup>
import { onMounted, ref } from 'vue'
import axios from 'axios'

const staffMembers = ref([])
const editingId = ref(null)
const form = ref({
  name: '',
  email: '',
  password: '',
  phone_number: ''
})

const authHeaders = () => ({
  headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
})

const resetForm = () => {
  editingId.value = null
  form.value = {
    name: '',
    email: '',
    password: '',
    phone_number: ''
  }
}

const loadStaff = async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/admin/staff', authHeaders())
    staffMembers.value = response.data
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to load staff')
  }
}

const editStaff = (staff) => {
  editingId.value = staff.id
  form.value = {
    name: staff.name,
    email: staff.email,
    password: '',
    phone_number: staff.phone_number || ''
  }
}

const saveStaff = async () => {
  try {
    if (editingId.value) {
      await axios.put(`http://localhost:5000/api/admin/staff/${editingId.value}`, form.value, authHeaders())
    } else {
      await axios.post('http://localhost:5000/api/admin/staff', form.value, authHeaders())
    }
    alert(editingId.value ? 'Staff updated successfully' : 'Staff created successfully')
    resetForm()
    await loadStaff()
  } catch (error) {
    alert(error.response?.data?.message || 'Failed to save staff')
  }
}

onMounted(loadStaff)
</script>

<template>
  <div class="container mt-4">
    <h2>Manage Staff</h2>
    <form @submit.prevent="saveStaff" class="mb-4 mx-auto" style="max-width: 600px;">
    <div class="row g-2 mb-4">
      <div class="col-12">
        <input v-model="form.name" class="form-control" placeholder="Name" required />
      </div>
    </div>

    <div class="row g-2 mb-4">
      <div class="col-12">
        <input v-model="form.email" type="email" class="form-control" placeholder="Email" required />
      </div>
    </div>

    <div class="row g-2 mb-4">
      <div class="col-12">
        <input v-model="form.password" type="password" class="form-control" placeholder="Password" :required="!editingId" />
      </div>
    </div>

    <div class="row g-2 mb-4">
      <div class="col-12">
        <input v-model="form.phone_number" class="form-control" placeholder="Phone Number" />
      </div>
    </div>

    <div class="row g-2 text-center">
      <div class="col-md-12">
        <button class="btn btn-success" type="submit">{{ editingId ? 'Update Staff' : 'Create Staff' }}</button>
        <button class="btn btn-secondary ms-2" type="button" @click="resetForm">Reset</button>
      </div>
    </div>
    </form>

    <div class="table-responsive">
      <table class="table table-striped">
        <thead>
          <tr><th>ID</th><th>Name</th><th>Email</th><th>Phone</th><th>Action</th></tr>
        </thead>
        <tbody>
          <tr v-for="staff in staffMembers" :key="staff.id">
            <td>{{ staff.id }}</td>
            <td>{{ staff.name }}</td>
            <td>{{ staff.email }}</td>
            <td>{{ staff.phone_number || '-' }}</td>
            <td><button class="btn btn-sm btn-warning" @click="editStaff(staff)">Edit</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
