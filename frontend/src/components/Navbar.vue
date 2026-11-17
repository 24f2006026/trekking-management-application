<script setup>
import { computed } from 'vue'
// import { useRouter } from 'vue-router'
const role = computed(() => localStorage.getItem('role') || 'guest')

function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('role')
  window.location.href = '/login'
}
function home() {
  window.location.href = '/'
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-success shadow-sm">
    <div class="container">
      <a class="navbar-brand fw-bold" href="#" @click="home">TrekHub</a>
      <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav">
        <span class="navbar-toggler-icon"></span>
      </button>
      <div class="collapse navbar-collapse" id="navbarNav">
        <ul class="navbar-nav ms-auto align-items-lg-center">
          <li class="nav-item"><router-link class="nav-link" to="/">Home</router-link></li>
          <li class="nav-item"><router-link class="nav-link" to="/about">About</router-link></li>
          <li class="nav-item"><router-link class="nav-link" to="/login">Login</router-link></li>
          <li class="nav-item"><router-link class="nav-link" to="/signup">Sign Up</router-link></li>
          <li v-if="role !== 'guest'" class="nav-item">
            <button class="btn btn-outline-light btn-sm ms-2" @click="logout">Logout</button>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>

<style scoped>
.navbar-brand {
  letter-spacing: 0.04em;
}
.nav-link {
  color: rgba(255,255,255,0.9) !important;
}
</style>

