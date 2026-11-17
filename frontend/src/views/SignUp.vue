<template>
  <div class="auth-shell">
    <div class="card auth-card shadow-lg">
      <div class="card-body p-4 p-md-5">
        <h2 class="fw-bold mb-2">Create your account</h2>
        <p class="text-muted mb-4">Join the trekking community and start planning your next adventure.</p>
        <form @submit.prevent="signup">
          <div class="mb-3">
            <label for="name" class="form-label">Full name</label>
            <input type="text" class="form-control" id="name" v-model="username" required>
          </div>
          <div class="mb-3">
            <label for="email" class="form-label">Email address</label>
            <input type="email" class="form-control" id="email" v-model="email" required>
          </div>
          <div class="mb-3">
            <label for="password" class="form-label">Password</label>
            <input type="password" class="form-control" id="password" v-model="password" required>
          </div>
          <div class="mb-3">
            <label for="phone" class="form-label">Phone Number</label>
            <input type="text" class="form-control" id="phone" v-model="phone_number">
          </div>
          <button type="submit" class="btn btn-outline-success w-100">Create Account</button>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"
import axios from "axios"
import { useRouter } from "vue-router"

const router = useRouter()

const username = ref("")
const password = ref("")
const email = ref("")
const phone_number = ref("")

async function signup() {
  try {
    await axios.post("http://localhost:5000/api/signup", {
      username: username.value,
      email: email.value,
      password: password.value,
      phone_number: phone_number.value
    })

    alert("Account created successfully. Please login.")
    router.push("/login")
  } catch (error) {
    alert(error.response?.data?.message || "Signup failed. Please try again.")
  }
}
</script>

<style scoped>
.auth-shell {
  min-height: 85vh;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #f5fcf7, #e8f7ec);
}
.auth-card {
  width: min(100%, 500px);
  border: none;
  border-radius: 1rem;
}
</style>
