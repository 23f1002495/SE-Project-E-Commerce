<template>
  <div class="app-root" :style="{ backgroundImage: `url(${bgImage})` }">
    <div class="bg-overlay" aria-hidden="true"></div>

    <router-view v-slot="{ Component }">
      <component :is="Component" :key="$route.fullPath" />
    </router-view>
  </div>
</template>

<script setup>
import bgImage from './assets/bg-login.jpg'
</script>

<style>
.app-root{
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  overflow: auto;
  background-repeat: no-repeat;
  background-position: center center;
  background-size: cover;
  font-family: system-ui, Avenir, Helvetica, Arial, sans-serif;
}
.bg-overlay{
  position: fixed;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: linear-gradient(180deg, rgba(0,0,0,0.12), rgba(0,0,0,0.04));
}
.app-root > * { 
  position: relative; 
  z-index: 2; 
}

.page-fade-enter-active, .page-fade-leave-active{
  transition: opacity 420ms cubic-bezier(.2,.9,.3,1), transform 420ms cubic-bezier(.2,.9,.3,1);
}
.page-fade-enter-from{ 
  opacity: 0; 
  transform: translateY(8px) scale(.998); 
}
.page-fade-enter-to{ 
  opacity: 1; 
  transform: none; 
}
.page-fade-leave-from{ 
  opacity: 1; 
  transform: none; 
}
.page-fade-leave-to{ opacity: 0; transform: translateY(-6px) scale(.996); }

@keyframes navPop{ 
  0%{ opacity:0; transform: translateY(-12px) scale(.985) } 
  60%{ opacity:1; transform: translateY(0) scale(1.01) } 
  100%{ transform:none } }
@keyframes floatSmall{ 
  0%{ transform: translateY(0) } 
  100%{ transform: translateY(-6px) } }

.nav-entrance{ animation: navPop 640ms cubic-bezier(.2,.9,.3,1) both }
.float-img{ animation: floatSmall 6s ease-in-out infinite alternate }


.btn{ transition: transform 180ms ease, box-shadow 180ms ease }
.btn:active{ transform: translateY(2px) scale(.995) }

</style>