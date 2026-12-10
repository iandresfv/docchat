import { Code, PrivacyLayout, Processors, Section } from "./privacy-parts"

/** A translation of `privacy.en.tsx`: it says exactly what the English says, nothing more. */
export function PrivacyEs() {
  return (
    <PrivacyLayout
      back="Volver a DocChat"
      title="Privacidad"
      intro={
        <>
          DocChat es un proyecto de demostración. Guarda lo que necesita para
          responder preguntas sobre tus documentos, y nada para hacer publicidad
          ni para perfilarte. Por favor, no subas documentos confidenciales ni
          datos personales de otras personas.
        </>
      }
    >
      <Section title="Las respuestas las escribe un modelo de IA">
        <p>
          Cada respuesta la genera un modelo de lenguaje a partir de fragmentos
          de tu documento. Puede estar equivocada o incompleta aunque cite una
          página: revisa las páginas citadas antes de confiar en ella.
        </p>
      </Section>

      <Section title="Qué se guarda">
        <ul className="list-disc space-y-2 pl-5">
          <li>
            <strong>Tu cuenta:</strong> el correo, el nombre y la dirección de
            la imagen que comparte tu cuenta de Google o de GitHub, y cuándo
            iniciaste sesión por última vez. Para una cuenta creada así no se
            guarda ninguna contraseña.
          </li>
          <li>
            <strong>Tus documentos:</strong> cada PDF que subes, su texto
            dividido en fragmentos y los embeddings de esos fragmentos.
          </li>
          <li>
            <strong>Tus conversaciones:</strong> las preguntas, las respuestas,
            los fragmentos citados y tus calificaciones de útil o no útil.
          </li>
          <li>
            <strong>Consumo:</strong> cuántos tokens usó cada respuesta y cuánto
            costó, y cuántas páginas tenía cada subida, para aplicar los límites
            diarios y mensuales.
          </li>
          <li>
            <strong>Registros del servidor:</strong> la dirección y la ruta de
            cada solicitud, que se guardan para investigar errores y abusos. Se
            rotan, así que solo quedan los más recientes.
          </li>
        </ul>
      </Section>

      <Section title="Quién más los procesa">
        <p>
          Estos servicios participan en las respuestas, cada uno bajo su propia
          política de privacidad:
        </p>
        <Processors
          what={{
            Anthropic:
              "Recibe cada pregunta junto con los fragmentos recuperados para ella, y escribe la respuesta.",
            "Voyage AI":
              "Recibe el texto de cada PDF que subes, y cada pregunta, para calcular los embeddings que se usan en la búsqueda.",
            Google:
              "Confirma quién eres cuando inicias sesión con Google, y envía tu correo, tu nombre y tu imagen.",
            GitHub:
              "Confirma quién eres cuando inicias sesión con GitHub, y envía tu correo, tu nombre y tu imagen.",
            Cloudflare:
              "Transporta cada solicitud entre tu navegador y el servidor, así que ve tu dirección IP.",
          }}
        />
      </Section>

      <Section title="Cookies y almacenamiento">
        <p>
          Dos cookies, ambas necesarias para iniciar sesión, y ninguna cookie de
          analítica ni de publicidad: <Code>docchat_refresh</Code> mantiene tu
          sesión iniciada hasta por siete días, y <Code>docchat_oauth</Code>{" "}
          dura los diez minutos de un inicio de sesión con Google o GitHub. Tus
          preferencias de tema, idioma y chat se quedan en el almacenamiento
          local de tu navegador.
        </p>
      </Section>

      <Section title="Borrar tus datos">
        <p>
          Eliminar un documento borra su archivo, sus fragmentos y sus
          conversaciones. Eliminar tu cuenta, en Ajustes, borra todo lo anterior
          de una vez y cierra tu sesión en todos los dispositivos. Solo quedan
          los contadores de consumo, sin ningún vínculo contigo, para que los
          límites los sigan incluyendo.
        </p>
        <p>
          La base de datos se respalda una vez al día, y cada respaldo se
          elimina a los siete días: lo que borras desaparece de los respaldos
          una semana después. Los archivos subidos no se respaldan.
        </p>
      </Section>
    </PrivacyLayout>
  )
}
