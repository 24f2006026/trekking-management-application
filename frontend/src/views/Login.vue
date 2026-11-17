<template>
  <div class="auth-shell">
    <div class="card auth-card shadow-lg">
      <div class="card-body p-4 p-md-5">
        <h2 class="fw-bold mb-2">Welcome back</h2>
        <p class="text-muted mb-4">Sign in to continue your trekking journey.</p>
        <form @submit.prevent="login">
          <div class="mb-3">
            <label for="email" class="form-label">Email address</label>
            <input type="email" class="form-control" id="email" v-model="email" required>
          </div>
          <div class="mb-3">
            <label for="password" class="form-label">Password</label>
            <input type="password" class="form-control" id="password" v-model="password" required>
          </div>
          <button type="submit" class="btn btn-success w-100">Sign In</button>
        </form>
        <p class="mt-3 mb-0 text-center small text-muted">
          New here? <router-link to="/signup">Create an account</router-link>
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"
import axios from "axios"
import { useRouter } from "vue-router"

const router = useRouter()
const email = ref("")
const password = ref("")

async function login() {
  try {
    const response = await axios.post("http://localhost:5000/api/login", {
      email: email.value,
      password: password.value
    })

    if (response.data.success) {
      localStorage.setItem("token", response.data.token)
      localStorage.setItem("role", response.data.user.role)
      router.push(`/${response.data.redirect_to}`)
    }
  } catch (error) {
    alert(error.response?.data?.message || "Login failed. Please try again.")
  }
}
</script>

<style scoped>
.auth-shell {
  min-height: 85vh;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #f4fff7, #e8f7ef);
}
.auth-card {
  width: min(100%, 460px);
  border: none;
  border-radius: 1rem;
}
</style>

