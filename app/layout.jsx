import './style.css'
import Nav from './nav'

export const metadata = {
  title: 'Foundry — cold outreach to Indian startup founders',
  description: 'Add your background, find the founders worth writing to, send a short email that is true and personal.',
}

export default function Layout({children}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{__html: "try{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t}catch(e){}"}} />
        <Nav />
        <main>{children}</main>
        <footer>
          <span>Foundry is an assignment build. Emails go to your own test inbox only — never to a real founder.</span>
          <span>Startup data: YC public directory, Wikipedia (CC BY-SA).</span>
        </footer>
      </body>
    </html>
  )
}
