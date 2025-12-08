import hpImg from '../assets/hp.jpeg'
import asusImg from '../assets/Asus.jpeg'
import dellImg from '../assets/Dell_India.jpeg'
import iphoneImg from '../assets/iphone.jpeg'
import headphonesImg from '../assets/headphones.jpg'

const products = [
  {
    id: 0,
    name: "HP 15 ULTRA 5 LAPTOP",
    image: hpImg,
    category: 'laptops',
    specs: "Intel Core Ultra 5\n16GB RAM + 1TB SSD 5.4hz clock speed",
    category: 'laptops',
    priceOld: "86,451",
    priceNew: "68,490"
  },
  {
    id: 1,
    name: "ASUS VIVOBOOK 15",
    image: asusImg,
    category: 'laptops',
    specs: "13th Gen Intel i5\n16GB RAM + 512GB SSD 5.0hz clock speed",
    category: 'laptops',
    priceOld: "86,990",
    priceNew: "59,990"
  },
  {
    id: 2,
    name: "DELL INSPIRON 15",
    image: dellImg,
    category: 'laptops',
    specs: "11th Gen Intel i7\n16GB RAM + 1TB SSD 4.8hz clock speed",
    category: 'laptops',
    priceOld: "92,990",
    priceNew: "72,990"
  }
  ,
  {
    id: 3,
    name: "APPLE iPhone 14 Pro",
    image: iphoneImg,
    specs: "A16 Bionic Chip\n6GB RAM + 128GB Storage",
    category: 'mobiles',
    priceOld: "1,29,900",
    priceNew: "1,19,900"
  },
  {
    id: 4,
    name: "Wireless Noise-Cancelling Headphones",
    image: headphonesImg,
    specs: "Active Noise Cancellation\nUp to 30 hours battery life",
    category: 'headphones',
    priceOld: "14,990",
    priceNew: "9,990"
  }
]

export default products
